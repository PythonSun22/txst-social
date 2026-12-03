"""Space feeds, ordered reads and transactional likes (FR-30/50/60–66/90)."""
import base64
import binascii
import math
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import and_, or_, select, text, update
from sqlalchemy.orm import Session
from images.recovery import retry_image
from images.lifecycle import can_retry_image, image_processing_state
from worker_control import control

from auth import (
    bearer,
    get_current_profile,
    get_optional_profile,
    require_verified_profile,
)
from database import get_db
from images.schemas import ImagePreviewResponse
from images import storage as image_storage
from models import Ban, Follow, ImageUpload, ImageVariant, Post, PostLike, PostMedia, Profile, Space
from posts.schemas import FeedResponse, LikeResponse, PostCreate, PostMediaResponse, PostResponse

router = APIRouter(prefix="/posts", tags=["posts"])


def visible_to(viewer: Profile | None):
    return and_(Post.deleted_at.is_(None), or_(
        Post.status == "approved", Post.author_id == viewer.id if viewer else False,
    ))


def check_ban(db: Session, profile: Profile, space_id: UUID):
    ban = db.get(Ban, (space_id, profile.id))
    if ban and (ban.expires_at is None or ban.expires_at > datetime.now(timezone.utc)):
        raise HTTPException(403, "You cannot write in this space while banned.")


def processing_state(post: Post, assets: list[ImageUpload], paused: bool) -> tuple[str, bool]:
    """One precedence order for owner notices and retry controls (FR-90–92)."""
    if post.status != "pending":
        return post.status, False
    states = {image_processing_state(upload)[0] for upload in assets}
    if "image_rejected" in states:
        return "image_rejected", False
    if "failed" in states:
        return "failed", False
    retry = post.moderation_exhausted_at is not None or any(can_retry_image(upload) for upload in assets)
    if paused or post.moderation_error or "service_unavailable" in states:
        return "service_unavailable", retry
    return ("waiting_images" if "waiting" in states else "waiting_moderation"), retry


def serialize_posts(db: Session, posts: list[Post], viewer: Profile | None) -> list[PostResponse]:
    """Batch related records; feed length does not multiply database queries."""
    if not posts:
        return []
    ids = [p.id for p in posts]
    authors = {p.id: p for p in db.scalars(select(Profile).where(Profile.id.in_(
          {p.author_id for p in posts if p.author_id}
      ))).all()}
    spaces = {s.id: s.name for s in db.scalars(select(Space).where(Space.id.in_({p.space_id for p in posts}))).all()}
    attachments: dict[UUID, list[PostMediaResponse]] = {pid: [] for pid in ids}
    for media in db.scalars(select(PostMedia).where(PostMedia.post_id.in_(ids)).order_by(PostMedia.position)).all():
        attachments[media.post_id].append(PostMediaResponse(position=media.position, width=media.width, height=media.height))
    liked = set(db.scalars(select(PostLike.post_id).where(
        PostLike.post_id.in_(ids), PostLike.user_id == viewer.id,
    )).all()) if viewer else set()
    pending_images = [post.id for post in posts if post.status == "pending" and post.type == "image"]
    assets: dict[UUID, list[ImageUpload]] = {pid: [] for pid in pending_images}
    if pending_images:
        for post_id, upload in db.execute(select(PostMedia.post_id, ImageUpload)
                .join(ImageUpload, PostMedia.image_upload_id == ImageUpload.id)
                .where(PostMedia.post_id.in_(pending_images))).all():
            assets[post_id].append(upload)
    result = []
    for post in posts:
        author = authors.get(post.author_id)
        name = (author.display_name or author.username) if author and author.deleted_at is None else "Former student"
        state, retry = processing_state(post, assets.get(post.id, []), control.paused.is_set())
        result.append(PostResponse(
            id=post.id, author=name, author_id=post.author_id, title=post.title, body=post.body, url=post.url,
            can_delete=bool(viewer and viewer.id == post.author_id and viewer.email_verified_at),
            type=post.type, status=post.status, created_at=post.created_at,
            moderation_failed=post.moderation_exhausted_at is not None,
            processing_state=state, can_retry=bool(retry and viewer and viewer.id == post.author_id),
            like_count=post.like_count, comment_count=post.comment_count,
            liked=post.id in liked, media=attachments[post.id],
            author_avatar_upload_id=author.profile_image_upload_id if author and author.deleted_at is None and author.suspended_at is None else None, space_name=spaces[post.space_id]
        ))
    return result


def encode_cursor(post: Post, sort: str = "new") -> str:
    if sort == "new":
        value = f"{post.created_at.isoformat()}|{post.id}"
    else:
        rank = post.hot_rank if sort == "hot" else post.like_count
        value = f"{sort}|{rank}|{post.id}"
    return base64.urlsafe_b64encode(value.encode()).decode()


def decode_cursor(cursor: str, sort: str = "new"):
    try:
        parts = base64.b64decode(cursor, altchars=b'-_', validate=True).decode().split('|')
        if sort == "new":
            stamp, identity = parts
            rank = datetime.fromisoformat(stamp)
            if rank.tzinfo is None:
                raise ValueError()
        else:
            order, value, identity = parts
            if order != sort:
                raise ValueError()
            rank = float(value) if sort == "hot" else int(value)
            if not math.isfinite(rank) or (sort == "top" and not 0 <= rank <= 2147483647):
                raise ValueError()
        return rank, UUID(identity)
    except (ValueError, UnicodeError, binascii.Error):
        raise HTTPException(422, "Invalid feed cursor.") from None


@router.get("", response_model=FeedResponse)
def list_posts(
    response: Response, cursor: str | None = Query(default=None, max_length=200),
    space: str = Query(default="general", max_length=64),
    limit: int = Query(default=20, ge=1, le=50),
    viewer: Profile | None = Depends(get_optional_profile), db: Session = Depends(get_db),
    sort: Literal["new", "hot", "top"] = "new",
    spaces: Annotated[list[str] | None, Query(min_length=1)] = None,
) -> FeedResponse:
    """FR-60–66: sort one destination or a selection of General and followed spaces."""
    if spaces is not None:
        selected = set(spaces)
        followed = selected - {"general"}
        if followed:
            if viewer is None:
                raise HTTPException(401, "Sign in to customize your feed.")
            allowed = set(db.scalars(select(Space.slug).where(
                Space.slug.in_(followed), Space.deleted_at.is_(None),
                Space.kind.in_(["college", "community"]),
                or_(Space.id == viewer.home_college_id,
                    Space.id.in_(select(Follow.space_id).where(Follow.user_id == viewer.id))),
            )).all())
            if allowed != followed:
                raise HTTPException(403, "Choose General, your main college, or spaces and colleges you follow.")
    else:
        selected = {space}
    column = {"new": Post.created_at, "hot": Post.hot_rank, "top": Post.like_count}[sort]
    if sort == "hot":
        # Some connections round float output; a cursor must retain the exact stored rank.
        db.execute(text("SET LOCAL extra_float_digits = 3"))
    query = select(Post).join(Space, Post.space_id == Space.id).where(
        Space.slug.in_(selected) if spaces is not None else Space.slug == space,
        Space.deleted_at.is_(None), visible_to(viewer),
    )
    if cursor:
        rank, identity = decode_cursor(cursor, sort)
        query = query.where(or_(column < rank, and_(column == rank, Post.id < identity)))
    rows = list(db.scalars(query.order_by(column.desc(), Post.id.desc()).limit(limit + 1)).all())
    response.headers["Cache-Control"] = "no-store"
    return FeedResponse(items=serialize_posts(db, rows[:limit], viewer),
                        next_cursor=encode_cursor(rows[limit - 1], sort) if len(rows) > limit else None)


@router.get("/me", response_model=list[PostResponse], summary="Get the current user's posts")
def get_my_posts(
    response: Response,
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
) -> list[PostResponse]:
    response.headers["Cache-Control"] = "no-store"
    posts = db.scalars(
        select(Post)
        .where(
            Post.author_id == profile.id,
            Post.deleted_at.is_(None),
            Post.status.in_(["approved", "pending"]),
        )
        .order_by(Post.created_at.desc())
    ).all()
    return serialize_posts(db, list(posts), profile)


@router.get("/user/{author_id}", response_model=list[PostResponse])
def get_user_posts(
    author_id: UUID,
    response: Response,
    viewer: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
) -> list[PostResponse]:
    """List a student's public, approved posts for their profile page."""
    author = db.scalar(select(Profile).where(
        Profile.id == author_id,
        Profile.deleted_at.is_(None),
        Profile.suspended_at.is_(None),
    ))
    if author is None:
        raise HTTPException(404, "Profile not found.")
    response.headers["Cache-Control"] = "no-store"
    posts = db.scalars(
        select(Post)
        .where(
            Post.author_id == author_id,
            Post.deleted_at.is_(None),
            Post.status == "approved",
        )
        .order_by(Post.created_at.desc(), Post.id.desc())
    ).all()
    return serialize_posts(db, list(posts), viewer)


@router.post("", response_model=PostResponse, status_code=201)
def create_post(
    payload: PostCreate, response: Response, profile: Profile = Depends(require_verified_profile),
    db: Session = Depends(get_db),
) -> PostResponse:
    """Atomically save a pending post and ordered, owned attachments; retries are idempotent."""
    # Serialize submissions per author, including retries with the same key.
    db.execute(select(Profile.id).where(Profile.id == profile.id).with_for_update())
    existing = db.scalar(select(Post).where(Post.author_id == profile.id, Post.submission_id == payload.submission_id))
    if existing:
        ids = list(db.scalars(select(PostMedia.image_upload_id).where(PostMedia.post_id == existing.id).order_by(PostMedia.position)).all())
        if (existing.title != payload.title or existing.body != payload.body or ids != payload.image_ids or existing.deleted_at or db.get(Space, existing.space_id).slug != payload.space):
            raise HTTPException(409, "This submission was already saved with different content. Reload before creating another post.")
        response.headers["Cache-Control"] = "no-store"
        return serialize_posts(db, [existing], profile)[0]
    space = db.scalar(select(Space).where(Space.slug == payload.space, Space.deleted_at.is_(None)))
    if space is None:
        raise HTTPException(404, "This space is not found.")
    check_ban(db, profile, space.id)
    uploads = list(db.scalars(select(ImageUpload).where(
        ImageUpload.id.in_(payload.image_ids), ImageUpload.owner_id == profile.id,
        ImageUpload.uploaded_at.is_not(None), ImageUpload.deleted_at.is_(None),
        ImageUpload.purpose == "post", ImageUpload.processing_status.not_in(["blocked", "failed"]),
    ).order_by(ImageUpload.id).with_for_update()).all()) if payload.image_ids else []
    if len(uploads) != len(payload.image_ids):
        raise HTTPException(422, "Every image must be your own completed upload.")
    by_id = {u.id: u for u in uploads}
    now = datetime.now(timezone.utc)
    post = Post(id=uuid4(), author_id=profile.id, space_id=space.id,
                submission_id=payload.submission_id, title=payload.title, body=payload.body,
                type="image" if uploads else "text", status="pending", created_at=now,
                like_count=0, comment_count=0, hot_rank=now.timestamp() / 45000)
    db.add(post)
    db.flush()
    for position, image_id in enumerate(payload.image_ids):
        upload = by_id[image_id]
        version = db.get(ImageVariant, (image_id, "expanded")) if upload.processing_status == "ready" else None
        db.add(PostMedia(post_id=post.id, position=position, image_upload_id=image_id,
                         object_key=version.object_key if version else upload.object_key,
                         width=version.width if version else upload.width,
                         height=version.height if version else upload.height))
    db.execute(update(Space).where(Space.id == space.id).values(post_count=Space.post_count + 1))
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return serialize_posts(db, [post], profile)[0]


def load_visible_post(db: Session, post_id: UUID, viewer: Profile | None, lock: bool = False) -> Post:
    query = select(Post).join(Space, Post.space_id == Space.id).where(
        Post.id == post_id, Space.deleted_at.is_(None), visible_to(viewer),
    )
    post = db.scalar(query.with_for_update(of=Post) if lock else query)
    if post is None:
        raise HTTPException(404, "Post not found.")
    return post


@router.get("/{post_id}", response_model=PostResponse)
def get_post(post_id: UUID, response: Response,
             viewer: Profile | None = Depends(get_optional_profile), db: Session = Depends(get_db)):
    """Refresh a card's screening outcome without losing feed pagination (FR-90)."""
    response.headers["Cache-Control"] = "no-store"
    return serialize_posts(db, [load_visible_post(db, post_id, viewer)], viewer)[0]


@router.get("/{post_id}/media/{position}/preview", response_model=ImagePreviewResponse)
def preview_post_image(
    post_id: UUID, position: int, response: Response,
    viewer: Profile | None = Depends(get_optional_profile),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db),
    variant: str = Query(default="preview", pattern="^(preview|expanded)$"),
) -> ImagePreviewResponse:
    """Issue a short-lived private image URL only after checking post visibility."""
    load_visible_post(db, post_id, viewer)
    media = db.get(PostMedia, (post_id, position))
    if media is None:
        raise HTTPException(404, "Image not found.")
    response.headers["Cache-Control"] = "no-store"
    version = db.get(ImageVariant, (media.image_upload_id, variant)) if media.image_upload_id else None
    if version is None:
        raise HTTPException(409, "Image versions are not ready. Please try again shortly.")
    return ImagePreviewResponse(url=image_storage.sign_preview(version.object_key, credentials.credentials if credentials else None))


def set_like(db: Session, post_id: UUID, profile: Profile, liked: bool) -> LikeResponse:
    post = load_visible_post(db, post_id, profile, lock=True)
    if post.status not in ("approved", "pending"):
        raise HTTPException(409, "This post cannot receive likes.")
    check_ban(db, profile, post.space_id)
    previous = db.get(PostLike, (profile.id, post_id))
    delta = 0
    if liked and previous is None:
        db.add(PostLike(user_id=profile.id, post_id=post_id))
        delta = 1
    elif not liked and previous is not None:
        db.delete(previous)
        delta = -1
    if delta:
        post.like_count += delta
        post.hot_rank = math.log10(max(post.like_count, 1)) + post.created_at.timestamp() / 45000
        if post.author_id:
            db.execute(update(Profile).where(Profile.id == post.author_id).values(post_karma=Profile.post_karma + delta))
    db.commit()
    return LikeResponse(liked=liked, like_count=post.like_count)


@router.put("/{post_id}/like", response_model=LikeResponse)
def like_post(post_id: UUID, response: Response, profile: Profile = Depends(require_verified_profile), db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return set_like(db, post_id, profile, True)


@router.delete("/{post_id}/like", response_model=LikeResponse)
def unlike_post(post_id: UUID, response: Response, profile: Profile = Depends(require_verified_profile), db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return set_like(db, post_id, profile, False)


@router.delete("/{post_id}", status_code=204, summary="Soft-delete your own post")
def delete_own_post(
    post_id: UUID,
    profile: Profile = Depends(require_verified_profile),
    db: Session = Depends(get_db),
) -> Response:
    """Mark the caller's post deleted while retaining its database row (FR-34)."""
    # Reference-removal triggers lock uploads. Match creation/profile/cleanup
    # order so multi-image deletion cannot deadlock with profile replacement.
    db.execute(select(Profile.id).where(Profile.id == profile.id).with_for_update())
    post = db.scalar(select(Post).where(
        Post.id == post_id,
        Post.author_id == profile.id,
        Post.deleted_at.is_(None),
    ).with_for_update())
    if post is None:
        # Do not disclose whether another user's post exists.
        raise HTTPException(404, "Post not found.")

    post.deleted_at = datetime.now(timezone.utc)
    db.execute(update(Space).where(Space.id == post.space_id).values(post_count=Space.post_count - 1))
    db.commit()
    return Response(status_code=204)


@router.post('/{post_id}/retry-screening', response_model=PostResponse)
def retry_screening(post_id: UUID, response: Response,
    profile: Profile = Depends(require_verified_profile), db: Session = Depends(get_db)):
    """Retry owned, private content; every image and post must still pass screening."""
    if control.paused.is_set():
        raise HTTPException(503, 'Screening is temporarily unavailable. Your post remains private; try again when service is restored.')
    db.execute(select(Profile.id).where(Profile.id == profile.id).with_for_update())
    post = db.scalar(select(Post).where(Post.id == post_id, Post.author_id == profile.id,
        Post.deleted_at.is_(None)).with_for_update())
    if post is None:
        raise HTTPException(404, 'Post not found.')
    if post.status != 'pending':
        raise HTTPException(409, 'Only pending posts can retry screening; rejected posts cannot bypass moderation.')
    assets = list(db.scalars(select(ImageUpload).join(PostMedia, PostMedia.image_upload_id == ImageUpload.id)
        .where(PostMedia.post_id == post.id).order_by(ImageUpload.id).with_for_update(of=ImageUpload)).all())
    for upload in assets:
        if upload.owner_id != profile.id or upload.deleted_at is not None:
            raise HTTPException(409, 'A post image is unavailable.')
        if upload.processing_status == 'blocked':
            raise HTTPException(409, 'An image was rejected by screening. Select another image.')
        retry_image(db, upload)
    now = datetime.now(timezone.utc)
    if post.moderation_lease_until and post.moderation_lease_until > now:
        raise HTTPException(409, 'Screening is already running.')
    if post.moderation_exhausted_at is not None:
        if post.moderation_next_attempt_at > now:
            raise HTTPException(429, 'Wait before retrying screening.')
        post.moderation_attempts = 0
        post.moderation_exhausted_at = None
        post.moderation_error = None
        post.moderation_claim = post.moderation_lease_until = None
        post.moderation_next_attempt_at = now
    db.commit()
    response.headers['Cache-Control'] = 'no-store'
    return serialize_posts(db, [post], profile)[0]
