"""FR-93/96/97: report and appeal contracts; reporter and admin identity come from the session."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

ReportReason = Literal["spam", "harassment", "hate", "violence", "sexual_content", "misinformation", "other"]
AppealKind = Literal["removal", "dismissal"]
AppealStatus = Literal["open", "upheld", "overturned"]


def blank_to_none(value: str | None) -> str | None:
    return (value.strip() or None) if value is not None else None


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: ReportReason
    detail: str | None = Field(default=None, max_length=500)

    _detail = field_validator("detail")(blank_to_none)


class ReportResponse(BaseModel):
    id: UUID
    post_id: UUID
    reason: ReportReason
    status: Literal["open", "resolved", "dismissed"]
    created_at: datetime


class AppealCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=1000)


class AppealSummary(BaseModel):
    id: UUID
    kind: AppealKind
    status: AppealStatus
    message: str
    decision_note: str | None
    created_at: datetime
    decided_at: datetime | None


class MyReport(BaseModel):
    id: UUID
    post_id: UUID
    post_title: str
    reason: ReportReason
    detail: str | None
    status: Literal["open", "resolved", "dismissed"]
    resolution_note: str | None
    checking: bool
    can_appeal: bool
    appeal: AppealSummary | None
    created_at: datetime


class MyRemovedPost(BaseModel):
    post_id: UUID
    title: str
    can_appeal: bool
    appeal: AppealSummary | None


class MyReportsResponse(BaseModel):
    reports: list[MyReport]
    removed_posts: list[MyRemovedPost]


class AdminReport(BaseModel):
    reason: ReportReason
    detail: str | None
    status: Literal["open", "resolved", "dismissed"]
    resolution_note: str | None
    created_at: datetime


class AutomatedResult(BaseModel):
    label: str
    score: float
    decision: Literal["allow", "block"]
    policy_version: str | None
    created_at: datetime


class AdminAppeal(BaseModel):
    id: UUID
    kind: AppealKind
    status: AppealStatus
    message: str
    appellant: str
    created_at: datetime
    decision_note: str | None
    decided_at: datetime | None
    post_id: UUID
    post_title: str
    post_body: str | None
    post_status: Literal["pending", "approved", "blocked", "removed"]
    post_author: str
    space_name: str
    image_count: int
    reports: list[AdminReport]
    latest_check: AutomatedResult | None
    own_appeal: bool


class AppealDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["uphold", "overturn"]
    note: str | None = Field(default=None, max_length=1000)

    _note = field_validator("note")(blank_to_none)
