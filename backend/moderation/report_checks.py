"""FR-97/98: automated re-screening of reported posts, grouped one job per post.

A report never changes a post by itself. The worker re-screens the post with the
same rules as new posts: a flag removes it and resolves its open reports; a clean
result dismisses them with an explanation. Failures retry with the moderation
settings' limits. A failed check is not a violation; once exhausted, reporters
are told the review could not be completed and may appeal to a site admin.
"""
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import or_, select, update

from database import SessionLocal
from models import ModerationCheck, Post, PostReportCheck, Report, Space
from moderation.client import ModerationError, TextModerationResult
from moderation.context import CONTEXT_MODEL, ContextAssessment, should_recheck
from moderation.worker import (LEASE_SECONDS, Settings, Work, attachment_status, audit_label,
                               content_snapshot, is_blocked, screen)
from worker_control import WorkerControl, credential_error

logger = logging.getLogger(__name__)
POLICY_VERSION = "report-recheck-v1"
# A new report about a just-checked post waits this long, so a group of
# coordinated reporters cannot force a provider call each.
COOLDOWN_SECONDS = 600

REMOVED_NOTE = "Automated re-screening found a rule violation, so the post was removed."
DISMISSED_NOTE = ("Automated re-screening found no rule violation, so the post stays up. "
                  "You can appeal this decision.")
EXHAUSTED_NOTE = "Automated review could not be completed. You can appeal to a site admin."
ALREADY_REMOVED_NOTE = "This post was already removed."


def queue_check(db, post_id, now: datetime):
    """Queue (or join) the post's re-screen. Call with the post row locked."""
    check = db.get(PostReportCheck, post_id)
    if check is None:
        db.add(PostReportCheck(post_id=post_id, requested_at=now, attempts=0, next_attempt_at=now))
        return
    if check.requested_at is not None:
        return  # Already queued: this report is decided by that check.
    cooldown = check.last_checked_at + timedelta(seconds=COOLDOWN_SECONDS) if check.last_checked_at else now
    check.requested_at = now
    check.attempts = 0
    check.exhausted_at = None
    check.error = None
    check.next_attempt_at = max(now, cooldown)


def close_open_reports(db, post_id, status: str | None, note: str, now: datetime):
    """Explain the outcome on every open report; status None keeps them open."""
    values = {"resolution_note": note}
    if status is not None:
        values.update(status=status, resolved_at=now)
    db.execute(update(Report).where(Report.post_id == post_id, Report.status == "open").values(**values))


def eligible_checks(now: datetime):
    return select(PostReportCheck).join(Post, Post.id == PostReportCheck.post_id).join(
        Space, Post.space_id == Space.id,
    ).where(
        PostReportCheck.requested_at.is_not(None), PostReportCheck.exhausted_at.is_(None),
        PostReportCheck.next_attempt_at <= now,
        or_(PostReportCheck.lease_until.is_(None), PostReportCheck.lease_until <= now),
    ).order_by(PostReportCheck.requested_at, PostReportCheck.post_id).limit(1).with_for_update(
        of=PostReportCheck, skip_locked=True,
    )


def stop_check(check: PostReportCheck, now: datetime):
    check.requested_at = None
    check.claim = None
    check.lease_until = None
    check.last_checked_at = now


def claim_check(session_factory, settings: Settings, now: datetime) -> Work | None:
    with session_factory() as db:
        check = db.scalar(eligible_checks(now))
        if check is None:
            return None
        post = db.get(Post, check.post_id)
        space = db.get(Space, post.space_id)
        if post.deleted_at is not None or space.deleted_at is not None or post.status != "approved":
            # Nothing left to decide; an earlier removal already answered the reports.
            if post.status == "removed":
                close_open_reports(db, post.id, "resolved", ALREADY_REMOVED_NOTE, now)
            stop_check(check, now)
            db.commit()
            return None
        if check.attempts >= settings.max_attempts:
            # A process died during its final attempt before recording failure.
            exhaust(db, check, now, "attempt_limit")
            db.commit()
            return None
        digest, images = content_snapshot(db, post)
        token = uuid4()
        check.attempts += 1
        check.claim = token
        check.lease_until = now + timedelta(seconds=LEASE_SECONDS)
        work = Work(post.id, token, digest, f"{post.title}\n\n{post.body or ''}", images, post.type,
                    attachment_status(db, post, images))
        db.commit()  # Count the attempt before the network call.
        return work


def exhaust(db, check: PostReportCheck, now: datetime, code: str):
    check.exhausted_at = now
    check.error = code
    close_open_reports(db, check.post_id, None, EXHAUSTED_NOTE, now)
    stop_check(check, now)


def record_failure(db, check: PostReportCheck, settings: Settings, now: datetime, code: str, retry_after: float = 0):
    check.error = code
    check.claim = None
    check.lease_until = None
    if credential_error(code):
        check.attempts = max(0, check.attempts - 1)
        check.next_attempt_at = now + timedelta(seconds=settings.retry_seconds)
    elif check.attempts >= settings.max_attempts:
        exhaust(db, check, now, code)
    else:
        check.next_attempt_at = now + timedelta(seconds=min(3600, max(settings.retry_delay(check.attempts), retry_after)))


def finish_check(session_factory, settings: Settings, work: Work,
                 result: TextModerationResult | None, failure: ModerationError | None,
                 now: datetime, context: ContextAssessment | None = None):
    with session_factory() as db:
        post = db.scalar(select(Post).where(Post.id == work.post_id).with_for_update())
        check = db.scalar(select(PostReportCheck).where(PostReportCheck.post_id == work.post_id).with_for_update())
        if check is None or post is None or check.claim != work.claim:
            return
        if check.lease_until is None or check.lease_until <= now:
            return  # An expired worker cannot decide, even before another claim.
        if post.deleted_at is not None or post.status != "approved":
            if post.status == "removed":
                close_open_reports(db, post.id, "resolved", ALREADY_REMOVED_NOTE, now)
            stop_check(check, now)
            db.commit()
            return
        digest, _ = content_snapshot(db, post)
        if failure is None and digest != work.content_hash:
            failure = ModerationError("Content changed during screening.", code="content_changed")
        if (failure is None and result is not None and settings.context_recheck_enabled
                and work.post_type == "text" and should_recheck(result) and context is None):
            # Same rule as new posts: a needed context decision that never arrived is a failure.
            failure = ModerationError("Context screening returned no decision.", code="context_response")
        if failure is not None or result is None:
            code = failure.code if failure else "missing_result"
            record_failure(db, check, settings, now, code, failure.retry_after if failure else 0)
            db.commit()
            return
        label, score = audit_label(result)
        blocked = is_blocked(settings, work, result, context)
        provider_result = result.model_dump()
        if context is not None:
            provider_result["context_recheck"] = context.model_dump()
            provider_result["context_model"] = CONTEXT_MODEL
        db.add(ModerationCheck(
            post_id=post.id, label=label, score=score, decision="block" if blocked else "allow",
            model_version=result.model, latency_ms=result.latency_ms, provider_result=provider_result,
            content_hash=work.content_hash, policy_version=POLICY_VERSION, attempt=check.attempts,
        ))
        if blocked:
            post.status = "removed"
            close_open_reports(db, post.id, "resolved", REMOVED_NOTE, now)
        else:
            close_open_reports(db, post.id, "dismissed", DISMISSED_NOTE, now)
        check.attempts = 0
        check.error = None
        stop_check(check, now)
        db.commit()


def run_report_check_once(session_factory=SessionLocal, settings: Settings | None = None,
                          control: WorkerControl | None = None) -> bool:
    """Claim at most one reported post; never hold a transaction across provider I/O."""
    settings = settings or Settings.from_env()
    if control and control.paused.is_set():
        return False
    work = claim_check(session_factory, settings, datetime.now(timezone.utc))
    if work is None:
        return False
    worker_id = control.worker_id if control else "manual"
    logger.info("Report re-screen started worker_id=%s job_id=%s", worker_id, work.post_id)
    result, failure, context = None, None, None
    try:
        result, context = screen(work, settings)
    except ModerationError as error:
        failure = error
        logger.warning("Report re-screen failed worker_id=%s job_id=%s code=%s", worker_id, work.post_id, error.code)
        if control and credential_error(error.code):
            control.pause(error.code, work.post_id)
    except Exception:
        # Never log post text, image data, credentials or provider bodies.
        logger.error("Report re-screen interrupted worker_id=%s job_id=%s code=unexpected_failure", worker_id, work.post_id)
        failure = ModerationError("Screening failed.", code="unexpected_failure")
    finish_check(session_factory, settings, work, result, failure, datetime.now(timezone.utc), context)
    return True
