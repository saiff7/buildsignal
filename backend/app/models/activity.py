"""Schedule activities, dependencies, relationship link tables and assessment history."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base, utcnow


class Activity(Base):
    __tablename__ = "activities"
    __table_args__ = (
        UniqueConstraint("project_id", "activity_code"),
        Index("ix_activities_project_start", "project_id", "planned_start"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    activity_code: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(String(300))
    trade_type: Mapped[str | None] = mapped_column(String(64))
    work_area_id: Mapped[int | None] = mapped_column(ForeignKey("work_areas.id", ondelete="SET NULL"))
    trade_partner_id: Mapped[int | None] = mapped_column(ForeignKey("trade_partners.id", ondelete="SET NULL"))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    planned_start: Mapped[date | None] = mapped_column(Date)
    planned_finish: Mapped[date | None] = mapped_column(Date)
    actual_start: Mapped[date | None] = mapped_column(Date)
    actual_finish: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(32), default="NOT_STARTED")
    priority: Mapped[str] = mapped_column(String(16), default="NORMAL")
    external_schedule_id: Mapped[str | None] = mapped_column(String(64), index=True)
    source_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_records.id", ondelete="SET NULL"), index=True
    )
    # Cached result of the most recent assessment run (history lives in activity_assessments).
    readiness_status: Mapped[str | None] = mapped_column(String(16), index=True)
    readiness_assessed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ActivityDependency(Base):
    __tablename__ = "activity_dependencies"
    __table_args__ = (
        UniqueConstraint("predecessor_activity_id", "successor_activity_id"),
        CheckConstraint("predecessor_activity_id <> successor_activity_id", name="no_self_dependency"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    predecessor_activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), index=True)
    successor_activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), index=True)
    dependency_type: Mapped[str] = mapped_column(String(4), default="FS")
    relationship_source: Mapped[str | None] = mapped_column(String(200))
    source_record_id: Mapped[int | None] = mapped_column(ForeignKey("source_records.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class _LinkMixin:
    """Common columns explaining *how* a relationship was established and how reliable it is."""

    match_method: Mapped[str] = mapped_column(String(32))  # EXACT_ID | PROJECT_MAPPING | EXTERNAL_REFERENCE
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    relationship_source: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ActivityRfi(_LinkMixin, Base):
    __tablename__ = "activity_rfis"
    __table_args__ = (UniqueConstraint("activity_id", "rfi_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), index=True)
    rfi_id: Mapped[int] = mapped_column(ForeignKey("rfis.id", ondelete="CASCADE"), index=True)
    source_record_id: Mapped[int | None] = mapped_column(ForeignKey("source_records.id", ondelete="SET NULL"))


class ActivitySubmittal(_LinkMixin, Base):
    __tablename__ = "activity_submittals"
    __table_args__ = (UniqueConstraint("activity_id", "submittal_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), index=True)
    submittal_id: Mapped[int] = mapped_column(ForeignKey("submittals.id", ondelete="CASCADE"), index=True)
    source_record_id: Mapped[int | None] = mapped_column(ForeignKey("source_records.id", ondelete="SET NULL"))


class ActivityMaterial(_LinkMixin, Base):
    __tablename__ = "activity_materials"
    __table_args__ = (UniqueConstraint("activity_id", "material_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), index=True)
    source_record_id: Mapped[int | None] = mapped_column(ForeignKey("source_records.id", ondelete="SET NULL"))


class ActivityInspection(_LinkMixin, Base):
    __tablename__ = "activity_inspections"
    __table_args__ = (UniqueConstraint("activity_id", "inspection_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), index=True)
    inspection_id: Mapped[int] = mapped_column(ForeignKey("inspections.id", ondelete="CASCADE"), index=True)
    source_record_id: Mapped[int | None] = mapped_column(ForeignKey("source_records.id", ondelete="SET NULL"))


class AssessmentRun(Base):
    """One execution of the readiness engine over a project."""

    __tablename__ = "assessment_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(64))
    actor: Mapped[str] = mapped_column(String(120), default="system")
    reference_date: Mapped[date] = mapped_column(Date)
    rule_set_hash: Mapped[str] = mapped_column(String(64))
    rule_versions_json: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    activities_assessed: Mapped[int] = mapped_column(Integer, default=0)
    blocked: Mapped[int] = mapped_column(Integer, default=0)
    needs_review: Mapped[int] = mapped_column(Integer, default=0)
    at_risk: Mapped[int] = mapped_column(Integer, default=0)
    ready: Mapped[int] = mapped_column(Integer, default=0)
    findings_active: Mapped[int] = mapped_column(Integer, default=0)
    findings_created: Mapped[int] = mapped_column(Integer, default=0)
    findings_cleared: Mapped[int] = mapped_column(Integer, default=0)
    findings_reopened: Mapped[int] = mapped_column(Integer, default=0)


class ActivityAssessment(Base):
    """Historical classification of one activity in one assessment run (never overwritten)."""

    __tablename__ = "activity_assessments"
    __table_args__ = (UniqueConstraint("assessment_run_id", "activity_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_run_id: Mapped[int] = mapped_column(ForeignKey("assessment_runs.id", ondelete="CASCADE"), index=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id", ondelete="CASCADE"), index=True)
    classification: Mapped[str] = mapped_column(String(16))
    reasoning_json: Mapped[str] = mapped_column(Text)
    finding_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    assessed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
