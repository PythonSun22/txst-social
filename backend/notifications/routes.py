"""Read and acknowledge a signed-in student's engagement notifications."""
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import and_, distinct, func, or_, select, tuple_, update
from sqlalchemy.orm import Session

from auth import get_current_profile
from database import get_db
from models import Comment, Notification, Post, PostLike, Profile, Space, UserFollow
from notifications.schemas import NotificationInbox, NotificationItem

router = APIRouter(prefix="/notifications", tags=["notifications"])
INBOX_LIMIT = 30


def visible_events(recipient_id: UUID):
    """Resolve alerts against live content and relationships before bundling."""
    active_follow = select(UserFollow.follower_id).where(
        UserFollow.follower_id == Notification.actor_id,
        UserFollow.followed_id == Notification.recipient_id,
    ).exists()
    active_like = select(PostLike.user_id).where(
        PostLike.user_id == Notification.actor_id,
        PostLike.post_id == Notification.post_id,
    ).exists()
    return (
        select(
            Notification.group_id,
            Notification.id.label("latest_event_id"),
            Notification.kind,
            Notification.actor_id,
            func.coalesce(func.nullif(Profile.display_name, ""), Profile.username).label("actor_name"),
            Notification.post_id,
            Post.title.label("post_title"),
            Notification.created_at,
            Notification.read_at,
        )
        .select_from(Notification)
        .join(Profile, Profile.id == Notification.actor_id)
        .outerjoin(Post, Post.id == Notification.post_id)
        .outerjoin(Space, Space.id == Post.space_id)
        .outerjoin(Comment, Comment.id == Notification.comment_id)
        .where(
            Notification.recipient_id == recipient_id,
            Profile.deleted_at.is_(None),
            Profile.suspended_at.is_(None),
            or_(
                and_(Notification.kind == "follow", active_follow),
                and_(
                    Post.status == "approved",
                    Post.deleted_at.is_(None),
                    Space.deleted_at.is_(None),
                    or_(
                        and_(Notification.kind == "post_like", active_like),
                        and_(
                            Notification.kind == "post_comment",
                            Comment.status == "approved",
                            Comment.deleted_at.is_(None),
                        ),
                    ),
                ),
            ),
        )
        .cte("visible_notification_events")
    )


@router.get("", response_model=NotificationInbox, summary="Get your notification inbox")
def get_notifications(
    response: Response,
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
) -> NotificationInbox:
    """Return the latest 30 entries and count unread groups across the inbox."""
    events = visible_events(profile.id)
    groups = (
        select(
            events.c.group_id,
            func.count(distinct(events.c.actor_id)).label("actor_count"),
            func.count().label("event_count"),
            func.bool_or(events.c.read_at.is_(None)).label("unread"),
        )
        .group_by(events.c.group_id)
        .subquery()
    )
    ranked = select(
        events,
        func.row_number().over(
            partition_by=events.c.group_id,
            order_by=(events.c.created_at.desc(), events.c.latest_event_id.desc()),
        ).label("position"),
    ).subquery()
    rows = db.execute(
        select(
            ranked,
            groups.c.actor_count,
            groups.c.event_count,
            groups.c.unread,
            func.count().filter(groups.c.unread).over().label("unread_count"),
        )
        .join(groups, groups.c.group_id == ranked.c.group_id)
        .where(ranked.c.position == 1)
        .order_by(ranked.c.created_at.desc(), ranked.c.latest_event_id.desc())
        .limit(INBOX_LIMIT)
    ).mappings().all()
    response.headers["Cache-Control"] = "no-store"
    return NotificationInbox(
        items=[NotificationItem.model_validate(row) for row in rows],
        unread_count=rows[0]["unread_count"] if rows else 0,
    )


@router.patch("/read", status_code=204, summary="Mark all your notifications as read")
def read_all_notifications(
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
) -> Response:
    """Acknowledge all events already in the recipient's inbox."""
    db.execute(update(Notification).where(
        Notification.recipient_id == profile.id,
        Notification.read_at.is_(None),
    ).values(read_at=func.clock_timestamp()))
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.patch("/{event_id}/read", status_code=204, summary="Mark one notification entry as read")
def read_notification(
    event_id: UUID,
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
) -> Response:
    """Acknowledge a group through the latest event that the client displayed."""
    event = db.scalar(select(Notification).where(
        Notification.id == event_id,
        Notification.recipient_id == profile.id,
    ))
    if event:
        db.execute(update(Notification).where(
            Notification.recipient_id == profile.id,
            Notification.group_id == event.group_id,
            Notification.read_at.is_(None),
            tuple_(Notification.created_at, Notification.id) <= (event.created_at, event.id),
        ).values(read_at=func.clock_timestamp()))
        db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
