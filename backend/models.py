"""SQLAlchemy database models."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, Float, Computed, DateTime, ForeignKey, Index, Integer, Text, func, text, SmallInteger, Double
from sqlalchemy.dialects.postgresql import CITEXT, ENUM, JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import UserDefinedType


class Base(DeclarativeBase):
    pass


class Profile(Base):
    """Mirrors public.profiles.

    Kept in step with supabase/migrations by hand — when one changes, change
    both in the same commit.

    id is auth.users(id): Supabase Auth owns credentials, this table owns
    everything the application needs about a person.
    """

    __tablename__ = "profiles"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    username: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    username_chosen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    academic_setup_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    display_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    major: Mapped[str | None] = mapped_column(Text, nullable=True)
    major_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("public.majors.id", ondelete="SET NULL"), nullable=True
    )
    student_level: Mapped[str | None] = mapped_column(
        ENUM(
            "freshman",
            "sophomore",
            "junior",
            "senior",
            "graduate",
            name="profile_student_level",
            create_type=False,
        ),
        nullable=True,
    )
    profile_image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    profile_image_upload_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.image_uploads.id", ondelete="SET NULL"),
        nullable=True,
    )
    banner_image_upload_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.image_uploads.id", ondelete="SET NULL"),
        nullable=True,
    )
    pending_profile_image_upload_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.image_uploads.id", ondelete="SET NULL"), nullable=True)
    pending_banner_image_upload_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.image_uploads.id", ondelete="SET NULL"), nullable=True)

    # Mirrored from auth.users by trigger. Never write these from here.
    email: Mapped[str | None] = mapped_column(CITEXT, unique=True, nullable=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Replaces the old free-text college field.
    home_college_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.colleges.space_id", ondelete="SET NULL"), nullable=True)

    # Denormalized caches and account permissions.
    post_karma: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    comment_karma: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")

    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class Space(Base):
    __tablename__ = "spaces"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    slug: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    rules: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    kind: Mapped[str] = mapped_column(ENUM("campus", "college", "community", name="space_kind", create_type=False), nullable=False)
    is_seeded: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    icon_image_upload_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("public.image_uploads.id", ondelete="SET NULL"), nullable=True,
    )

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    follower_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    post_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR, Computed("to_tsvector('english', name)", persisted=True))

class College(Base):
    __tablename__ = "colleges"
    __table_args__ = {"schema": "public"}

    space_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.spaces.id", ondelete="CASCADE"), primary_key=True)
    short_name: Mapped[str] = mapped_column(Text, nullable=False)
    crest_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    accent_hex: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")


class Major(Base):
    """An active TXST catalog major/degree choice for profiles."""

    __tablename__ = "majors"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    degree: Mapped[str] = mapped_column(Text, nullable=False)
    college_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.colleges.space_id", ondelete="RESTRICT"),
        nullable=False,
    )
    sort_order: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

class Post(Base):
    __tablename__ = "posts"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    space_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.spaces.id", ondelete="CASCADE"), nullable=False)
    author_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)

    type: Mapped[str] = mapped_column(ENUM("text", "link", "image", name="post_type", create_type=False), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)

    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    submission_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    like_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    comment_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    hot_rank: Mapped[float] = mapped_column(Double, nullable=False, server_default="0")

    status: Mapped[str] = mapped_column(ENUM("pending", "approved", "blocked", "removed", name="moderation_status", create_type=False), nullable=False, server_default="pending")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)

    # Durable worker state; provider calls run outside the transaction holding a claim.
    moderation_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    moderation_next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    moderation_claim: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    moderation_lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    moderation_exhausted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    moderation_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    search_vector: Mapped[str | None] = mapped_column(TSVECTOR, Computed("to_tsvector('english', title)", persisted=True))
class PostMedia(Base):
    """FR-32: ordered attachments, separate from the reusable upload asset."""

    __tablename__ = "post_media"
    __table_args__ = {"schema": "public"}
    post_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.posts.id", ondelete="CASCADE"), primary_key=True)
    # Migration trigger limits new/repositioned attachments to 0..3; legacy rows remain readable/updatable.
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    image_upload_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.image_uploads.id", ondelete="RESTRICT"), nullable=True)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ImageUpload(Base):
    """FR-32: private Storage object metadata; uploaded does not mean approved."""

    __tablename__ = "image_uploads"
    __table_args__ = (
        Index("image_uploads_owner_rate_idx", "owner_id", "created_at"),
        Index("image_asset_cleanup_idx", "asset_cleanup_after", "id",
              postgresql_where=text("files_deleted_at is null and asset_cleanup_after is not null")),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), nullable=False)
    bucket_id: Mapped[str] = mapped_column(Text, nullable=False, server_default="post-images")
    object_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    original_name: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purpose: Mapped[str] = mapped_column(Text, nullable=False, server_default="post")
    processing_status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    processing_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    processing_next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    processing_claim: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    processing_lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    recovery_required: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    original_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    original_cleanup_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    original_cleanup_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_reserved_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    upload_method: Mapped[str] = mapped_column(Text, nullable=False, server_default="authenticated")
    upload_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    asset_cleanup_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, server_default=text("now()+interval '24 hours'"))
    asset_cleanup_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    asset_cleanup_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    files_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ImageStorageObject(Base):
    """Physical object or held write capacity; deletion must be Storage-confirmed."""
    __tablename__ = "image_storage_objects"
    __table_args__ = (
        Index("image_storage_owner_idx", "owner_id", postgresql_where=text("deleted_at is null")),
        Index("image_storage_upload_idx", "image_upload_id"),
        Index("image_orphan_cleanup_idx", "cleanup_after", postgresql_where=text("deleted_at is null and image_upload_id is null")),
        {"schema": "public"},
    )
    object_key: Mapped[str] = mapped_column(Text, primary_key=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="RESTRICT"), nullable=False)
    image_upload_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.image_uploads.id", ondelete="RESTRICT"), nullable=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    covered_by_reservation: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    attempt_claim: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    cleanup_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()+interval '24 hours'"))
    cleanup_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    cleanup_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class ImageVariant(Base):
    __tablename__ = "image_variants"
    __table_args__ = {"schema": "public"}
    image_upload_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.image_uploads.id", ondelete="CASCADE"), primary_key=True)
    name: Mapped[str] = mapped_column(Text, primary_key=True)
    object_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(Text, nullable=False, server_default="image/webp")


class ImageProcessingCheck(Base):
    __tablename__ = "image_processing_checks"
    __table_args__ = {"schema": "public"}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    image_upload_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.image_uploads.id", ondelete="CASCADE"), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    policy_version: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    provider_result: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Follow(Base):
    __tablename__ = "follows"
    __table_args__ = {"schema": "public"}

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), primary_key=True)
    space_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.spaces.id", ondelete="CASCADE"), primary_key=True)
    muted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    followed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class UserFollow(Base):
    """A student's follow relationship with another student."""

    __tablename__ = "user_follows"
    __table_args__ = {"schema": "public"}

    follower_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), primary_key=True
    )
    followed_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), primary_key=True
    )
    followed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class PostLike(Base):
    __tablename__ = "post_likes"
    __table_args__ = {"schema": "public"}

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), primary_key=True)
    post_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.posts.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class LtreeType(UserDefinedType):
    cache_ok = True
    def get_col_spec(self, **kw):
        return "LTREE"
    
class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    post_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.posts.id", ondelete="CASCADE"), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.comments.id", ondelete="CASCADE"), nullable=True)
    author_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)

    path: Mapped[str] = mapped_column(LtreeType(), nullable=False)
    depth: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    like_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    status: Mapped[str] = mapped_column(ENUM("pending", "approved", "blocked", "removed", name="moderation_status", create_type=False), nullable=False, server_default="pending")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR, Computed("to_tsvector('english', body)", persisted=True))
class CommentLike(Base):
    __tablename__ = "comment_likes"
    __table_args__ = {"schema": "public"}

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), primary_key=True)
    comment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.comments.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())    


class Notification(Base):
    """One engagement event in a recipient's private inbox."""

    __tablename__ = "notifications"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    recipient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"))
    actor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    post_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.posts.id", ondelete="CASCADE"))
    comment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.comments.id", ondelete="CASCADE"))
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Ban(Base):
    __tablename__ = "bans"
    __table_args__ = {"schema": "public"}

    space_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.spaces.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), primary_key=True)

    banned_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class Moderator(Base):
    __tablename__ = "moderators"
    __table_args__ = {"schema": "public"}

    space_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.spaces.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), primary_key=True)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class ModerationCheck(Base):
    __tablename__ = "moderation_checks"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    post_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.posts.id", ondelete="CASCADE"), nullable=True)
    comment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.comments.id", ondelete="CASCADE"), nullable=True)

    label: Mapped[str] = mapped_column(ENUM("clean", "harassment", "hate", "sexual_content", "violence", "self_harm", "spam", "illicit", "other", name="moderation_label", create_type=False), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    decision: Mapped[str] = mapped_column(ENUM("allow", "block", name="moderation_decision", create_type=False), nullable=False)

    model_version: Mapped[str] = mapped_column(Text, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider_result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    policy_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt: Mapped[int | None] = mapped_column(Integer, nullable=True)

    overridden_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)
    overridden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class Report(Base):
    __tablename__ = "reports"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    reporter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), nullable=False)
    post_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.posts.id", ondelete="CASCADE"), nullable=True)
    comment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.comments.id", ondelete="CASCADE"), nullable=True)
    reported_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), nullable=True)
    space_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.spaces.id", ondelete="CASCADE"), nullable=True)

    reason: Mapped[str] = mapped_column(ENUM("spam", "harassment", "hate", "violence", "sexual_content", "misinformation", "other", name="report_reason", create_type=False), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(ENUM("open", "resolved", "dismissed", name="report_status", create_type=False), nullable=False, server_default="open")

    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Shown to the reporter (20261130000000_post_reports_and_appeals.sql).
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PostReportCheck(Base):
    """One queued automated re-screen per reported post (FR-97); groups duplicate reports."""

    __tablename__ = "post_report_checks"
    __table_args__ = {"schema": "public"}

    post_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.posts.id", ondelete="CASCADE"), primary_key=True)
    requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    claim: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    exhausted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReportAppeal(Base):
    """An author's or reporter's appeal of a report outcome, decided by a site admin (FR-96)."""

    __tablename__ = "report_appeals"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    post_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.posts.id", ondelete="CASCADE"), nullable=False)
    appellant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(ENUM("removal", "dismissal", name="appeal_kind", create_type=False), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(ENUM("open", "upheld", "overturned", name="appeal_status", create_type=False), nullable=False, server_default="open")
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("public.profiles.id", ondelete="SET NULL"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
