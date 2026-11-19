"""Supporting construction records: RFIs, submittals, materials, deliveries and inspections."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Rfi(Base):
    __tablename__ = "rfis"
    __table_args__ = (UniqueConstraint("project_id", "rfi_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    rfi_number: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32))
    priority: Mapped[str | None] = mapped_column(String(16))
    submitted_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    response_date: Mapped[date | None] = mapped_column(Date)
    responsible_party: Mapped[str | None] = mapped_column(String(160))
    blocks_work: Mapped[bool] = mapped_column(Boolean, default=False)
    external_reference: Mapped[str | None] = mapped_column(String(64), index=True)
    source_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_records.id", ondelete="SET NULL"), index=True
    )


class Submittal(Base):
    __tablename__ = "submittals"
    __table_args__ = (UniqueConstraint("project_id", "submittal_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    submittal_number: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(300))
    specification_section: Mapped[str | None] = mapped_column(String(32))
    revision: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(32))
    submitted_date: Mapped[date | None] = mapped_column(Date)
    required_date: Mapped[date | None] = mapped_column(Date)
    review_date: Mapped[date | None] = mapped_column(Date)
    reviewer: Mapped[str | None] = mapped_column(String(160))
    external_reference: Mapped[str | None] = mapped_column(String(64), index=True)
    source_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_records.id", ondelete="SET NULL"), index=True
    )


class Material(Base):
    __tablename__ = "materials"
    __table_args__ = (UniqueConstraint("project_id", "material_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    material_code: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(String(300))
    supplier: Mapped[str | None] = mapped_column(String(160))
    quantity: Mapped[float | None] = mapped_column(Numeric(14, 3, asdecimal=False))
    unit: Mapped[str | None] = mapped_column(String(16))
    required_date: Mapped[date | None] = mapped_column(Date)
    criticality: Mapped[str | None] = mapped_column(String(16))
    # The submittal (and revision) the procurement release was based on, when supplied.
    submittal_number: Mapped[str | None] = mapped_column(String(32))
    submittal_revision: Mapped[int | None] = mapped_column()
    external_reference: Mapped[str | None] = mapped_column(String(64), index=True)
    source_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_records.id", ondelete="SET NULL"), index=True
    )


class Delivery(Base):
    __tablename__ = "deliveries"
    __table_args__ = (UniqueConstraint("project_id", "delivery_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    delivery_code: Mapped[str] = mapped_column(String(32))
    # Nullable on purpose: a delivery whose material reference cannot be resolved is kept (and flagged)
    # rather than silently attached to a guessed material.
    material_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id", ondelete="SET NULL"), index=True)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    actual_delivery_date: Mapped[date | None] = mapped_column(Date)
    delivery_status: Mapped[str] = mapped_column(String(32))
    quantity_received: Mapped[float | None] = mapped_column(Numeric(14, 3, asdecimal=False))
    delivery_reference: Mapped[str | None] = mapped_column(String(64), index=True)
    source_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_records.id", ondelete="SET NULL"), index=True
    )


class Inspection(Base):
    __tablename__ = "inspections"
    __table_args__ = (UniqueConstraint("project_id", "inspection_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    inspection_code: Mapped[str] = mapped_column(String(32))
    inspection_type: Mapped[str] = mapped_column(String(160))
    work_area_id: Mapped[int | None] = mapped_column(ForeignKey("work_areas.id", ondelete="SET NULL"))
    required_date: Mapped[date | None] = mapped_column(Date)
    scheduled_date: Mapped[date | None] = mapped_column(Date)
    completed_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(32))
    result: Mapped[str | None] = mapped_column(String(32))
    inspector: Mapped[str | None] = mapped_column(String(160))
    source_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_records.id", ondelete="SET NULL"), index=True
    )
