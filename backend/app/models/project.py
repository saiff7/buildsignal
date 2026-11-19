"""Project, organisation and configuration entities."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base, utcnow


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(200))
    project_type: Mapped[str | None] = mapped_column(String(80))
    start_date: Mapped[date | None] = mapped_column(Date)
    planned_finish_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class TradePartner(Base):
    __tablename__ = "trade_partners"
    __table_args__ = (UniqueConstraint("project_id", "external_reference"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    company_name: Mapped[str] = mapped_column(String(200))
    trade_type: Mapped[str | None] = mapped_column(String(64))
    external_reference: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE")
    source_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_records.id", ondelete="SET NULL"), index=True
    )


class User(Base):
    """Fictional demo users. These are simulated identities, not authentication principals."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(64))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("trade_partners.id", ondelete="SET NULL"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class WorkArea(Base):
    __tablename__ = "work_areas"
    __table_args__ = (UniqueConstraint("project_id", "area_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    area_code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(160))
    floor: Mapped[str | None] = mapped_column(String(32))
    zone: Mapped[str | None] = mapped_column(String(64))


class RequirementProfile(Base):
    """Which supporting record categories an activity of a given trade must have.

    Requirements are explicit configuration. If no profile exists for an activity's trade the engine
    raises REQUIREMENT_PROFILE_MISSING rather than assuming nothing is required.
    """

    __tablename__ = "requirement_profiles"
    __table_args__ = (UniqueConstraint("project_id", "trade_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    trade_type: Mapped[str] = mapped_column(String(64))
    requires_submittal: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_material: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_inspection: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_owner: Mapped[bool] = mapped_column(Boolean, default=True)
    requires_trade_partner: Mapped[bool] = mapped_column(Boolean, default=True)
    requires_work_area: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    updated_by: Mapped[str] = mapped_column(String(120), default="system")


class IdMapping(Base):
    """Documented project-specific identifier mapping (e.g. a logistics equipment tag -> material code)."""

    __tablename__ = "id_mappings"
    __table_args__ = (UniqueConstraint("project_id", "record_type", "source_system", "external_value"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    record_type: Mapped[str] = mapped_column(String(32))
    source_system: Mapped[str] = mapped_column(String(64))
    external_value: Mapped[str] = mapped_column(String(120))
    canonical_value: Mapped[str] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created_by: Mapped[str] = mapped_column(String(120), default="system")
