"""Shared request/response schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectCreate(BaseModel):
    project_code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9\-]+$")
    name: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    project_type: str | None = Field(default=None, max_length=80)
    start_date: date | None = None
    planned_finish_date: date | None = None


class ProjectOut(ORM):
    id: int
    project_code: str
    name: str
    description: str | None
    location: str | None
    project_type: str | None
    start_date: date | None
    planned_finish_date: date | None
    status: str
    created_at: datetime
    total_activities: int = 0
    open_findings: int = 0
    last_import_at: datetime | None = None


class EvidenceOut(ORM):
    id: int
    source_record_id: int | None
    evidence_type: str
    evidence_reference: str
    field_name: str | None
    quoted_value: str | None
    source_hash: str | None
    source_filename: str | None = None
    source_system: str | None = None
    source_locator: str | None = None
    external_id: str | None = None
    source_revision: int | None = None
    imported_at: datetime | None = None


class FindingOut(ORM):
    id: int
    project_id: int
    activity_id: int | None
    activity_code: str | None = None
    activity_description: str | None = None
    rule_code: str
    category: str
    severity: str
    classification_effect: str
    title: str
    description: str
    status: str
    condition_active: bool
    detection_timestamp: datetime
    last_detected_at: datetime
    rule_version: int
    confidence: float
    resolution_timestamp: datetime | None
    assigned_owner_id: int | None
    assigned_owner_name: str | None = None
    responsible_company: str | None = None
    evidence_count: int = 0


class ReviewActionOut(ORM):
    id: int
    finding_id: int
    action_type: str
    reviewer_id: int | None
    actor: str
    from_status: str | None
    to_status: str | None
    comment: str | None
    assigned_owner_id: int | None
    created_at: datetime
    reviewer_name: str | None = None
    assigned_owner_name: str | None = None
    finding_title: str | None = None
    activity_code: str | None = None


class ReviewRequest(BaseModel):
    action: Literal["ACKNOWLEDGE", "START_PROGRESS", "ADD_NOTE", "DISMISS"]
    comment: str | None = Field(default=None, max_length=4000)


class AssignRequest(BaseModel):
    owner_id: int
    comment: str | None = Field(default=None, max_length=4000)


class CommentRequest(BaseModel):
    comment: str = Field(min_length=1, max_length=4000)


class RuleConfigRequest(BaseModel):
    enabled: bool | None = None
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"] | None = None
    effect: Literal["BLOCKING", "REVIEW", "WARNING", "INFORMATIONAL"] | None = None
    params: dict[str, Any] | None = None
    reason: str = Field(min_length=10, max_length=1000)


class RequirementProfileRequest(BaseModel):
    requires_submittal: bool
    requires_material: bool
    requires_inspection: bool
    requires_owner: bool = True
    requires_trade_partner: bool = True
    requires_work_area: bool = True
    notes: str | None = Field(default=None, max_length=1000)
    reason: str = Field(min_length=10, max_length=1000)


class RoiRequest(BaseModel):
    weekly_activities: float = Field(ge=0, le=100000)
    current_minutes_per_activity: float = Field(ge=0, le=1440)
    expected_minutes_after: float = Field(ge=0, le=1440)
    working_weeks: float = Field(ge=1, le=53)
    loaded_hourly_cost: float = Field(ge=0, le=10000)
    adoption_pct: float = Field(ge=0, le=100)
    implementation_cost: float = Field(ge=0, le=1e9)
    annual_operating_cost: float = Field(ge=0, le=1e9)


class EvaluationRequest(BaseModel):
    suite: Literal["rules", "seed", "all"] = "all"


class NoteExtractRequest(BaseModel):
    project_id: int
    note: str = Field(min_length=3, max_length=6000)


class ExplainRequest(BaseModel):
    finding_id: int


class ExtractionReviewRequest(BaseModel):
    decision: Literal["ACCEPTED", "REJECTED"]
    comment: str | None = Field(default=None, max_length=2000)


class ImportCommitRequest(BaseModel):
    preview_token: str = Field(min_length=32, max_length=32)
