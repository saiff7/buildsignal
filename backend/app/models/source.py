"""Source provenance: files, records, import batches, declared and unresolved references."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, utcnow


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    batch_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="PENDING")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    records_processed: Mapped[int] = mapped_column(Integer, default=0)
    records_rejected: Mapped[int] = mapped_column(Integer, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text)


class SourceFile(Base):
    __tablename__ = "source_files"
    __table_args__ = (Index("ix_source_files_project_hash", "project_id", "sha256"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    import_batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))
    record_type: Mapped[str] = mapped_column(String(32))
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(8))
    sha256: Mapped[str] = mapped_column(String(64))
    file_size: Mapped[int] = mapped_column(Integer)
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    import_status: Mapped[str] = mapped_column(String(32))  # COMMITTED | FAILED
    imported_by: Mapped[str] = mapped_column(String(120))
    source_system: Mapped[str] = mapped_column(String(64))
    records_read: Mapped[int] = mapped_column(Integer, default=0)
    records_accepted: Mapped[int] = mapped_column(Integer, default=0)
    records_rejected: Mapped[int] = mapped_column(Integer, default=0)
    header_mapping_json: Mapped[str | None] = mapped_column(Text)
    outcome_counts_json: Mapped[str | None] = mapped_column(Text)


class SourceRecord(Base):
    """One accepted row from a source file, with its original values and a normalised payload."""

    __tablename__ = "source_records"
    __table_args__ = (Index("ix_source_records_identity", "project_id", "record_type", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_files.id", ondelete="CASCADE"), index=True)
    source_system: Mapped[str] = mapped_column(String(64))
    external_id: Mapped[str] = mapped_column(String(120))
    record_type: Mapped[str] = mapped_column(String(32))
    original_row_number: Mapped[int] = mapped_column(Integer)
    source_locator: Mapped[str] = mapped_column(String(120))  # "row 7", "/records/3", "Sheet1!A8"
    raw_payload_json: Mapped[str] = mapped_column(Text)  # original header -> original text value
    normalized_payload_json: Mapped[str] = mapped_column(Text)
    field_map_json: Mapped[str] = mapped_column(Text)  # canonical field -> original header
    payload_sha256: Mapped[str] = mapped_column(String(64))
    source_revision: Mapped[int] = mapped_column(Integer, default=0)
    source_timestamp: Mapped[datetime | None] = mapped_column(DateTime)
    # APPLIED | SUPERSEDED | UNCHANGED | CONFLICT | STALE
    apply_status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    source_file: Mapped[SourceFile] = relationship(lazy="joined")


class ImportRowError(Base):
    __tablename__ = "import_row_errors"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_file_id: Mapped[int] = mapped_column(ForeignKey("source_files.id", ondelete="CASCADE"), index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    source_locator: Mapped[str] = mapped_column(String(120))
    field_name: Mapped[str | None] = mapped_column(String(120))
    error_code: Mapped[str] = mapped_column(String(48))
    message: Mapped[str] = mapped_column(Text)


class DeclaredReference(Base):
    """A relationship claimed by a source record (e.g. an RFI row naming its related activity).

    Links between canonical records are always *derived* from declared references by the entity
    resolver, so a reference can be re-resolved when new data arrives, regardless of import order.
    """

    __tablename__ = "declared_references"
    __table_args__ = (Index("ix_declared_refs_from", "project_id", "from_type", "from_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    source_record_id: Mapped[int] = mapped_column(ForeignKey("source_records.id", ondelete="CASCADE"))
    from_type: Mapped[str] = mapped_column(String(32))
    from_key: Mapped[str] = mapped_column(String(120))
    to_type: Mapped[str] = mapped_column(String(32))
    to_value: Mapped[str] = mapped_column(String(160))
    field_name: Mapped[str] = mapped_column(String(120))
    attributes_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class UnresolvedReference(Base):
    """A declared reference that could not be resolved to exactly one record."""

    __tablename__ = "unresolved_references"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    declared_reference_id: Mapped[int] = mapped_column(ForeignKey("declared_references.id", ondelete="CASCADE"))
    source_record_id: Mapped[int] = mapped_column(ForeignKey("source_records.id", ondelete="CASCADE"))
    from_type: Mapped[str] = mapped_column(String(32))
    from_key: Mapped[str] = mapped_column(String(120))
    to_type: Mapped[str] = mapped_column(String(32))
    to_value: Mapped[str] = mapped_column(String(160))
    field_name: Mapped[str] = mapped_column(String(120))
    reason: Mapped[str] = mapped_column(String(16))  # NOT_FOUND | AMBIGUOUS
    candidates_json: Mapped[str] = mapped_column(Text, default="[]")
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DataQualitySnapshot(Base):
    __tablename__ = "data_quality_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    assessment_run_id: Mapped[int | None] = mapped_column(ForeignKey("assessment_runs.id", ondelete="CASCADE"))
    reference_date: Mapped[date] = mapped_column(Date)
    dimension: Mapped[str] = mapped_column(String(32))
    evaluated: Mapped[int] = mapped_column(Integer)
    passing: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
