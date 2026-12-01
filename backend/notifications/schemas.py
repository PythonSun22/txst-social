"""Display-safe notification inbox contracts."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class NotificationItem(BaseModel):
    """One individual alert or one bundle, represented by its latest event."""

    group_id: UUID
    latest_event_id: UUID
    kind: Literal["follow", "post_like", "post_comment"]
    actor_id: UUID
    actor_name: str
    actor_count: int
    event_count: int
    post_id: UUID | None
    post_title: str | None
    created_at: datetime
    unread: bool


class NotificationInbox(BaseModel):
    items: list[NotificationItem]
    unread_count: int
