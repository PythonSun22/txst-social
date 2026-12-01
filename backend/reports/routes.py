"""Post reports, appeals and the admin appeal queue (FR-93, FR-96, FR-97, FR-98).

A report only queues an automated re-screen (moderation/report_checks.py); report
counts never remove a post. The author of a removed post, or a reporter whose
report was dismissed or could not be reviewed, may appeal once. Site admins
(`profiles.is_admin`) decide appeals; an admin's decision is final.
"""
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import get_current_profile, require_verified_profile
from database import get_db
from models import ModerationCheck, Post, PostMedia, PostReportCheck, Profile, Report, ReportAppeal, Space
from moderation.report_checks import queue_check
from reports.schemas import (AdminAppeal, AdminReport, AppealCreate, AppealDecision, AppealSummary,
                             AutomatedResult, MyRemovedPost, MyReport, MyReportsResponse, ReportCreate,
                             ReportResponse)

router = APIRouter(tags=["reports"])

RESTORED_NOTE = "A site admin reviewed an appeal and restored this post."
ADMIN_REMOVED_NOTE = "A site admin reviewed an appeal and removed this post."
ALREADY_REVIEWED_NOTE = ("A site admin already reviewed and restored this post, so it was not re-screened. "
                         "You can appeal to a site admin.")


def require_admin(profile: Profile = Depends(get_current_profile)) -> Profile:
    if not profile.is_admin:
        # 404, not 403: the admin queue's existence is not advertised.
        raise HTTPException(404, "Not found.")
    return profile


def lock_post(db: Session, post_id: UUID) -> Post:
    post = db.scalar(select(Post).join(Space, Post.space_id == Space.id).where(
        Post.id == post_id, Post.deleted_at.is_(None), Space.deleted_at.is_(None),
    ).with_for_update(of=Post))
    if post is None:
        raise HTTPException(404, "Post not found.")
    return post


def summarize(appeal: ReportAppeal | None) -> AppealSummary | None:
    if appeal is None:
        return None
    return AppealSummary(id=appeal.id, kind=appeal.kind, status=appeal.status, message=appeal.message,
                         decision_note=appeal.decision_note, created_at=appeal.created_at,
                         decided_at=appeal.decided_at)


def reporter_can_appeal(report: Report, post: Post, check: PostReportCheck | None) -> bool:
    """Dismissed, or never reviewed because retries ran out; the post must still be up."""
    if post.status != "approved" or post.deleted_at is not None:
        return False
    exhausted = report.status == "open" and check is not None and check.requested_at is None and check.exhausted_at is not None
    return report.status == "dismissed" or exhausted


@router.post("/posts/{post_id}/report", response_model=ReportResponse, status_code=201,
             summary="Report a published post")
def report_post(post_id: UUID, payload: ReportCreate, response: Response,
                profile: Profile = Depends(require_verified_profile), db: Session = Depends(get_db)) -> ReportResponse:
    """Save one report per student per post and queue an automated re-screen (FR-97)."""
    post = lock_post(db, post_id)
    if post.status != "approved":
        # Pending/blocked posts are not public; removed ones need no report.
        raise HTTPException(409, "Only published posts can be reported.")
    if post.author_id == profile.id:
        raise HTTPException(409, "You cannot report your own post.")
    if db.scalar(select(Report.id).where(Report.reporter_id == profile.id, Report.post_id == post.id)):
        raise HTTPException(409, "You already reported this post.")
    now = datetime.now(timezone.utc)
    report = Report(reporter_id=profile.id, post_id=post.id, space_id=post.space_id,
                    reason=payload.reason, detail=payload.detail, status="open", created_at=now)
    restored = db.scalar(select(ReportAppeal.id).where(
        ReportAppeal.post_id == post.id, ReportAppeal.kind == "removal", ReportAppeal.status == "overturned",
    ).limit(1))
    if restored:
        # An admin's restore is final for the automated check; only another admin review can change it.
        report.status, report.resolution_note, report.resolved_at = "dismissed", ALREADY_REVIEWED_NOTE, now
    db.add(report)
    if not restored:
        queue_check(db, post.id, now)
    try:
        db.commit()
    except IntegrityError:
        # The unique (reporter, post) index caught a concurrent duplicate.
        db.rollback()
        raise HTTPException(409, "You already reported this post.") from None
    response.headers["Cache-Control"] = "no-store"
    return ReportResponse(id=report.id, post_id=post.id, reason=report.reason, status=report.status,
                          created_at=report.created_at)


@router.get("/reports/mine", response_model=MyReportsResponse, summary="Your reports, removed posts and appeals")
def my_reports(response: Response, profile: Profile = Depends(get_current_profile),
               db: Session = Depends(get_db)) -> MyReportsResponse:
    response.headers["Cache-Control"] = "no-store"
    rows = db.execute(select(Report, Post).join(Post, Report.post_id == Post.id).where(
        Report.reporter_id == profile.id, Post.deleted_at.is_(None),
    ).order_by(Report.created_at.desc())).all()
    removed = list(db.scalars(select(Post).where(
        Post.author_id == profile.id, Post.status == "removed", Post.deleted_at.is_(None),
    ).order_by(Post.created_at.desc())).all())
    post_ids = {post.id for _, post in rows} | {post.id for post in removed}
    checks = {c.post_id: c for c in db.scalars(select(PostReportCheck).where(
        PostReportCheck.post_id.in_(post_ids))).all()} if post_ids else {}
    appeals = {(a.post_id, a.kind): a for a in db.scalars(select(ReportAppeal).where(
        ReportAppeal.appellant_id == profile.id)).all()}
    reports = []
    for report, post in rows:
        check = checks.get(post.id)
        appeal = appeals.get((post.id, "dismissal"))
        reports.append(MyReport(
            id=report.id, post_id=post.id, post_title=post.title, reason=report.reason, detail=report.detail,
            status=report.status, resolution_note=report.resolution_note, created_at=report.created_at,
            checking=report.status == "open" and check is not None and check.requested_at is not None,
            can_appeal=appeal is None and reporter_can_appeal(report, post, check), appeal=summarize(appeal),
        ))
    removed_posts = [MyRemovedPost(post_id=post.id, title=post.title,
                                   can_appeal=(post.id, "removal") not in appeals,
                                   appeal=summarize(appeals.get((post.id, "removal")))) for post in removed]
    return MyReportsResponse(reports=reports, removed_posts=removed_posts)


@router.post("/posts/{post_id}/appeal", response_model=AppealSummary, status_code=201,
             summary="Appeal a report outcome")
def appeal(post_id: UUID, payload: AppealCreate, response: Response,
           profile: Profile = Depends(require_verified_profile), db: Session = Depends(get_db)) -> AppealSummary:
    """The author appeals a removal; a reporter appeals a dismissal. One appeal each."""
    post = lock_post(db, post_id)
    if post.author_id == profile.id:
        if post.status != "removed":
            raise HTTPException(409, "Only removed posts can be appealed by their author.")
        kind = "removal"
    else:
        report = db.scalar(select(Report).where(Report.reporter_id == profile.id, Report.post_id == post.id))
        if report is None or not reporter_can_appeal(report, post, db.get(PostReportCheck, post.id)):
            raise HTTPException(409, "There is no report decision on this post for you to appeal.")
        kind = "dismissal"
    if db.scalar(select(ReportAppeal.id).where(ReportAppeal.appellant_id == profile.id,
                                               ReportAppeal.post_id == post.id, ReportAppeal.kind == kind)):
        raise HTTPException(409, "You already appealed this decision.")
    item = ReportAppeal(post_id=post.id, appellant_id=profile.id, kind=kind, message=payload.message,
                        status="open", created_at=datetime.now(timezone.utc))
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You already appealed this decision.") from None
    response.headers["Cache-Control"] = "no-store"
    return summarize(item)


def admin_view(db: Session, appeals: list[ReportAppeal], admin: Profile) -> list[AdminAppeal]:
    if not appeals:
        return []
    post_ids = {a.post_id for a in appeals}
    posts = {p.id: p for p in db.scalars(select(Post).where(Post.id.in_(post_ids))).all()}
    people = {p.id: p for p in db.scalars(select(Profile).where(Profile.id.in_(
        {a.appellant_id for a in appeals} | {p.author_id for p in posts.values() if p.author_id}))).all()}
    spaces = {s.id: s.name for s in db.scalars(select(Space).where(
        Space.id.in_({p.space_id for p in posts.values()}))).all()}
    reports: dict[UUID, list[AdminReport]] = {pid: [] for pid in post_ids}
    for report in db.scalars(select(Report).where(Report.post_id.in_(post_ids)).order_by(Report.created_at)).all():
        reports[report.post_id].append(AdminReport(reason=report.reason, detail=report.detail, status=report.status,
                                                   resolution_note=report.resolution_note, created_at=report.created_at))
    latest: dict[UUID, AutomatedResult] = {}
    for check in db.scalars(select(ModerationCheck).where(ModerationCheck.post_id.in_(post_ids))
                            .order_by(ModerationCheck.created_at)).all():
        latest[check.post_id] = AutomatedResult(label=check.label, score=check.score, decision=check.decision,
                                                policy_version=check.policy_version, created_at=check.created_at)
    images = dict(db.execute(select(PostMedia.post_id, func.count()).where(PostMedia.post_id.in_(post_ids))
                             .group_by(PostMedia.post_id)).all())

    def name(profile_id):
        person = people.get(profile_id)
        return (person.display_name or person.username) if person and person.deleted_at is None else "Former student"

    return [AdminAppeal(
        id=a.id, kind=a.kind, status=a.status, message=a.message, appellant=name(a.appellant_id),
        created_at=a.created_at, decision_note=a.decision_note, decided_at=a.decided_at,
        post_id=a.post_id, post_title=posts[a.post_id].title, post_body=posts[a.post_id].body,
        post_status=posts[a.post_id].status, post_author=name(posts[a.post_id].author_id),
        space_name=spaces[posts[a.post_id].space_id], image_count=images.get(a.post_id, 0),
        reports=reports[a.post_id], latest_check=latest.get(a.post_id), own_appeal=a.appellant_id == admin.id,
    ) for a in appeals]


@router.get("/admin/appeals", response_model=list[AdminAppeal], summary="Site admin appeal queue")
def list_appeals(response: Response, status: str = Query(default="open", pattern="^(open|decided)$"),
                 admin: Profile = Depends(require_admin), db: Session = Depends(get_db)) -> list[AdminAppeal]:
    """Open appeals oldest first, or the 50 most recent decisions (FR-96)."""
    response.headers["Cache-Control"] = "no-store"
    query = select(ReportAppeal)
    query = (query.where(ReportAppeal.status == "open").order_by(ReportAppeal.created_at) if status == "open"
             else query.where(ReportAppeal.status != "open").order_by(ReportAppeal.decided_at.desc()))
    return admin_view(db, list(db.scalars(query.limit(50)).all()), admin)


@router.post("/admin/appeals/{appeal_id}/decision", response_model=AdminAppeal, summary="Decide an appeal")
def decide_appeal(appeal_id: UUID, payload: AppealDecision, response: Response,
                  admin: Profile = Depends(require_admin), db: Session = Depends(get_db)) -> AdminAppeal:
    """Uphold keeps the automated outcome; overturn restores or removes the post."""
    found = db.scalar(select(ReportAppeal).where(ReportAppeal.id == appeal_id))
    if found is None:
        raise HTTPException(404, "Appeal not found.")
    # Lock order post -> appeal, matching report_post, so decisions cannot interleave.
    post = db.scalar(select(Post).where(Post.id == found.post_id).with_for_update())
    item = db.scalar(select(ReportAppeal).where(ReportAppeal.id == appeal_id).with_for_update())
    if item.status != "open":
        raise HTTPException(409, "This appeal was already decided.")
    if item.appellant_id == admin.id:
        raise HTTPException(409, "Another admin must decide your own appeal.")
    now = datetime.now(timezone.utc)
    outcome = "upheld" if payload.decision == "uphold" else "overturned"
    if outcome == "overturned":
        if item.kind == "removal":
            if post.status != "removed":
                raise HTTPException(409, "This post is no longer removed.")
            post.status, post.removed_by = "approved", None
            report_values = {"status": "dismissed", "resolution_note": RESTORED_NOTE}
            reports_from = ("resolved",)
        else:
            if post.status != "approved":
                raise HTTPException(409, "This post is no longer published.")
            post.status, post.removed_by = "removed", admin.id
            report_values = {"status": "resolved", "resolution_note": ADMIN_REMOVED_NOTE}
            reports_from = ("open", "dismissed")
            # A queued re-screen has nothing left to decide.
            db.execute(update(PostReportCheck).where(PostReportCheck.post_id == post.id).values(
                requested_at=None, claim=None, lease_until=None))
        db.execute(update(Report).where(Report.post_id == post.id, Report.status.in_(reports_from)).values(
            resolved_by=admin.id, resolved_at=now, **report_values))
        # Other reporters' identical appeals are answered by the same decision.
        db.execute(update(ReportAppeal).where(
            ReportAppeal.post_id == post.id, ReportAppeal.kind == item.kind,
            ReportAppeal.status == "open", ReportAppeal.id != item.id,
        ).values(status="overturned", decided_by=admin.id, decided_at=now, decision_note=payload.note))
    item.status, item.decided_by, item.decided_at, item.decision_note = outcome, admin.id, now, payload.note
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return admin_view(db, [item], admin)[0]
