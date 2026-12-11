"""FR-90–92: durable, oldest-first University screening with bounded retries.

Posts are committed before this worker can see them. Attempts and leases survive
restarts; only the current claim may atomically publish a result and its audit.
"""
import hashlib
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Event
from uuid import UUID, uuid4

from sqlalchemy import or_, select

from database import SessionLocal
from models import ImageUpload, ImageVariant, ModerationCheck, Post, PostMedia, Space
from moderation.client import ModerationError, TextModerationResult, moderate_content
from moderation.context import (CONTEXT_MODEL, ContextAssessment, candidate_blocks,
                                moderate_context, should_recheck)
from images.worker_storage import image_data_url, read_image
from worker_control import WorkerControl, credential_error

logger = logging.getLogger(__name__)
POLICY_VERSION = "university-any-flag-v1"
CONTEXT_POLICY_VERSION = "university-context-recheck-v3"
LEASE_SECONDS = 300


@dataclass(frozen=True)
class Settings:
    max_attempts: int = 3
    retry_seconds: int = 30
    poll_seconds: int = 2
    context_recheck_enabled: bool = False

    @classmethod
    def from_env(cls):
        values = {
            "max_attempts": int(os.getenv("MODERATION_MAX_ATTEMPTS", "3")),
            "retry_seconds": int(os.getenv("MODERATION_RETRY_SECONDS", "30")),
            "poll_seconds": int(os.getenv("MODERATION_POLL_SECONDS", "2")),
            "context_recheck_enabled": os.getenv("MODERATION_CONTEXT_RECHECK_ENABLED", "false").lower() == "true",
        }
        if not 1 <= values["max_attempts"] <= 10 or not all(
            1 <= values[key] <= 3600 for key in ("retry_seconds", "poll_seconds")
        ):
            raise ValueError("Invalid moderation worker settings.")
        return cls(**values)

    def retry_delay(self, attempts: int) -> int:
        return min(3600, self.retry_seconds * 4 ** (attempts - 1))


@dataclass(frozen=True)
class Work:
    post_id: UUID
    claim: UUID
    content_hash: str
    text: str
    images: tuple[str, ...]
    post_type: str
    asset_status: str = "ready"


def moderation_image_input(key: str) -> str:
    """Screen stored optimized bytes; works with private and loopback Storage."""
    return image_data_url(read_image(key))


def content_snapshot(db, post: Post) -> tuple[str, tuple[str, ...]]:
    media = list(db.scalars(select(PostMedia).where(
        PostMedia.post_id == post.id,
    ).order_by(PostMedia.position)).all())
    content = [post.title, post.body, post.type, post.url, str(post.space_id),
               post.edited_at.isoformat() if post.edited_at else None,
               [(m.position, str(m.image_upload_id), m.object_key) for m in media]]
    digest = hashlib.sha256(json.dumps(content, ensure_ascii=False).encode()).hexdigest()
    keys = []
    for item in media:
        version = db.get(ImageVariant, (item.image_upload_id, "expanded")) if item.image_upload_id else None
        keys.append(version.object_key if version else item.object_key)
    return digest, tuple(keys)


def attachment_status(db, post: Post, images: tuple[str, ...]) -> str:
    """'blocked' if any attachment was rejected, 'failed' if any is not ready, else 'ready'."""
    states = list(db.scalars(select(ImageUpload.processing_status).join(
        PostMedia, PostMedia.image_upload_id == ImageUpload.id,
    ).where(PostMedia.post_id == post.id)).all()) if images else []
    return ("blocked" if "blocked" in states else
            "failed" if len(states) != len(images) or any(state != "ready" for state in states) else "ready")


def eligible_posts(now: datetime):
    """Retry delay and lease expiry determine eligibility, independently of age."""
    return select(Post).join(Space, Post.space_id == Space.id).where(Space.kind.in_(("campus", "college", "community")), Space.deleted_at.is_(None),
        Post.status == "pending", Post.deleted_at.is_(None),
        Post.moderation_exhausted_at.is_(None), Post.moderation_next_attempt_at <= now,
        or_(Post.moderation_lease_until.is_(None), Post.moderation_lease_until <= now),
        # A rejection is final even if another attachment is waiting or failed.
        # Otherwise image work must finish before spending post-screening attempts.
        or_(
            select(ImageUpload.id).join(PostMedia, PostMedia.image_upload_id == ImageUpload.id).where(
                PostMedia.post_id == Post.id, ImageUpload.processing_status == "blocked",
            ).exists(),
            ~select(ImageUpload.id).join(PostMedia, PostMedia.image_upload_id == ImageUpload.id).where(
                PostMedia.post_id == Post.id,
                ImageUpload.processing_status.in_(["pending", "processing", "failed"]),
            ).exists(),
        ),
    ).order_by(Post.created_at, Post.id).limit(1).with_for_update(of=Post, skip_locked=True)


def claim_work(session_factory, settings: Settings, now: datetime) -> Work | None:
    with session_factory() as db:
        post = db.scalar(eligible_posts(now))
        if post is None:
            return None
        # A process can die during its final attempt, before recording failure.
        if post.moderation_attempts >= settings.max_attempts:
            post.moderation_exhausted_at = now
            post.moderation_error = "attempt_limit"
            post.moderation_claim = None
            post.moderation_lease_until = None
            db.commit()
            return None
        digest, images = content_snapshot(db, post)
        asset_status = attachment_status(db, post, images)
        token = uuid4()
        post.moderation_attempts += 1
        post.moderation_claim = token
        post.moderation_lease_until = now + timedelta(seconds=LEASE_SECONDS)
        work = Work(post.id, token, digest, f"{post.title}\n\n{post.body or ''}", images, post.type, asset_status)
        # Count before the network call so a crash cannot reset the retry budget.
        db.commit()
        return work


def record_failure(post: Post, settings: Settings, now: datetime, code: str, retry_after: float = 0):
    post.moderation_error = code
    if credential_error(code):
        post.moderation_attempts = max(0, post.moderation_attempts - 1)
        post.moderation_next_attempt_at = now + timedelta(seconds=settings.retry_seconds)
        return
    if post.moderation_attempts >= settings.max_attempts:
        post.moderation_exhausted_at = now
        post.moderation_next_attempt_at = now + timedelta(seconds=settings.retry_seconds)
    else:
        delay = max(settings.retry_delay(post.moderation_attempts), retry_after)
        # Do not overflow on a malformed server delay; never retry before its hint.
        try:
            post.moderation_next_attempt_at = now + timedelta(seconds=delay)
        except OverflowError:
            post.moderation_exhausted_at = now
            post.moderation_error = "invalid_retry_delay"


def audit_label(result: TextModerationResult) -> tuple[str, float]:
    if not result.blocked:
        return "clean", max(result.category_scores.values())
    candidates = [name for name, flagged in result.categories.items() if flagged]
    if not candidates:
        return "other", max(result.category_scores.values())
    category = max(candidates, key=lambda name: result.category_scores[name])
    family = category.split("/")[0]
    label = {"sexual": "sexual_content", "self-harm": "self_harm"}.get(family, family)
    if label not in {"harassment", "hate", "sexual_content", "self_harm", "violence", "illicit"}:
        label = "other"
    return label, result.category_scores[category]


def screen(work: Work, settings: Settings) -> tuple[TextModerationResult, ContextAssessment | None]:
    """Provider calls for one claimed post; shared by new-post and report re-screening."""
    if work.post_type == "link":
        raise ModerationError("Link destinations are not screened.", code="unsupported_link")
    if (work.post_type == "image") != bool(work.images):
        raise ModerationError("Post attachments are inconsistent.", code="invalid_media")
    if work.asset_status == "failed":
        raise ModerationError("An attachment could not be processed.", code="image_processing_failed")
    if work.asset_status == "blocked":
        return TextModerationResult(flagged=True, categories={"other": True}, category_scores={"other": 1},
                                    model="image-any-flag-v1", latency_ms=0), None
    urls = tuple(moderation_image_input(key) for key in work.images)
    result = moderate_content(work.text, urls)
    context = None
    if settings.context_recheck_enabled and work.post_type == "text" and should_recheck(result):
        context = moderate_context(work.text)
    return result, context


def is_blocked(settings: Settings, work: Work, result: TextModerationResult, context: ContextAssessment | None) -> bool:
    return candidate_blocks(result, context) if (
        settings.context_recheck_enabled and work.post_type == "text"
    ) else result.blocked


def finish_work(session_factory, settings: Settings, work: Work,
                result: TextModerationResult | None, failure: ModerationError | None,
                now: datetime, context: ContextAssessment | None = None):
    with session_factory() as db:
        post = db.scalar(select(Post).where(Post.id == work.post_id).with_for_update())
        if post is None or post.moderation_claim != work.claim:
            return
        if post.moderation_lease_until is None or post.moderation_lease_until <= now:
            return  # An expired worker cannot publish, even before another claim.
        space = db.get(Space, post.space_id)
        if (post.status != "pending" or post.deleted_at is not None or space is None
                or space.deleted_at is not None or space.kind not in ("campus", "college", "community")):
            post.moderation_claim = None
            post.moderation_lease_until = None
            db.commit()
            return
        digest, _ = content_snapshot(db, post)
        if digest != work.content_hash:
            failure = ModerationError("Content changed during screening.", code="content_changed")
        if (failure is None and result is not None and settings.context_recheck_enabled
                and work.post_type == "text" and should_recheck(result) and context is None):
            failure = ModerationError("Context screening returned no decision.", code="context_response")
        if failure is not None:
            record_failure(post, settings, now, failure.code, failure.retry_after)
        elif result is not None:
            label, score = audit_label(result)
            blocked = is_blocked(settings, work, result, context)
            provider_result = result.model_dump()
            if context is not None:
                provider_result["context_recheck"] = context.model_dump()
                provider_result["context_model"] = CONTEXT_MODEL
            db.add(ModerationCheck(
                post_id=post.id, label=label, score=score,
                decision="block" if blocked else "allow", model_version=result.model,
                latency_ms=result.latency_ms, provider_result=provider_result,
                content_hash=work.content_hash,
                policy_version=CONTEXT_POLICY_VERSION if context is not None else POLICY_VERSION,
                attempt=post.moderation_attempts,
            ))
            post.status = "blocked" if blocked else "approved"
            post.moderation_error = None
        else:
            record_failure(post, settings, now, "missing_result")
        post.moderation_claim = None
        post.moderation_lease_until = None
        db.commit()


def run_once(session_factory=SessionLocal, settings: Settings | None = None, control: WorkerControl | None = None) -> bool:
    """Claim at most one post; never keep a DB transaction open across provider I/O."""
    settings = settings or Settings.from_env()
    if control and control.paused.is_set():
        return False
    work = claim_work(session_factory, settings, datetime.now(timezone.utc))
    if work is None:
        return False
    logger.info("Post screening started worker_id=%s job_id=%s", control.worker_id if control else "manual", work.post_id)
    result, failure, context = None, None, None
    try:
        result, context = screen(work, settings)
    except ModerationError as error:
        failure = error
        logger.warning("Post screening failed worker_id=%s job_id=%s code=%s",
                       control.worker_id if control else "manual", work.post_id, error.code)
        if control and credential_error(error.code):
            control.pause(error.code, work.post_id)
    except Exception:
        # Never log request bodies, private signed URLs, credentials, or provider errors.
        logger.error("Post screening interrupted worker_id=%s job_id=%s code=unexpected_failure",
                     control.worker_id if control else "manual", work.post_id)
        failure = ModerationError("Screening failed.", code="unexpected_failure")
    finish_work(session_factory, settings, work, result, failure, datetime.now(timezone.utc), context)
    return True


def run_worker(stop: Event, settings: Settings, control: WorkerControl | None = None):
    """One thread per API process; database claims coordinate multiple processes."""
    # Imported here: report_checks builds on this module's helpers.
    from moderation.report_checks import run_report_check_once
    last_error = None
    control = control or WorkerControl()
    while not stop.is_set() and not control.paused.is_set():
        try:
            # New posts first; report re-screens use the same provider and retry budget.
            worked = run_once(settings=settings, control=control) or run_report_check_once(settings=settings, control=control)
            if last_error is not None:
                logger.info("Moderation worker recovered and resumed screening.")
                last_error = None
        except Exception as error:
            sqlstate = getattr(getattr(error, "orig", None), "sqlstate", None)
            signature = sqlstate or type(error).__name__
            if signature != last_error:
                if sqlstate == "42703":
                    logger.error(
                        "Moderation database columns are missing. Apply "
                        "20260926000000_automatic_post_moderation.sql to this database."
                    )
                else:
                    logger.error(
                        "Moderation database operation failed (SQLSTATE %s); "
                        "check the migration and database availability.",
                        sqlstate or "unknown",
                    )
                last_error = signature
            stop.wait(max(30, settings.poll_seconds))
            continue
        if not worked:
            stop.wait(settings.poll_seconds)
