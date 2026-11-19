"""Import pipeline: validate -> parse -> map -> normalise -> classify -> preview -> commit.

Revision policy (imports never silently overwrite):
  * NEW        - no prior record with this key: canonical record created.
  * UPDATE     - higher source revision than the applied record: canonical record updated; the previous
                 source record is kept and marked SUPERSEDED.
  * UNCHANGED  - same revision and identical business payload as a stored version (duplicate revision).
  * CONFLICT   - same revision but different business payload: stored for provenance, NOT applied;
                 the readiness engine raises a revision-conflict finding.
  * STALE      - lower revision than the applied record: stored, NOT applied.
  * REJECTED   - row failed validation; recorded with its error reasons.

Committing a file whose SHA-256 was already committed for the same project and category is a no-op.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.exceptions import AppError, NotFoundError, ValidationFailedError
from app.core.hashing import canonical_json, payload_hash, sha256_hex
from app.database import utcnow
from app.models import (
    Activity,
    DeclaredReference,
    Delivery,
    ImportBatch,
    ImportRowError,
    Inspection,
    Material,
    Project,
    Rfi,
    SourceFile,
    SourceRecord,
    Submittal,
    TradePartner,
)
from app.services.audit.chain import append_event
from app.services.ingestion.parsers import (
    ParsedRow,
    detect_extension,
    parse_content,
    safe_display_name,
    validate_content,
)
from app.services.ingestion.templates import SPECS, FieldSpec, HeaderMapping, RecordTypeSpec, map_headers
from app.services.normalization.normalizers import (
    NormalizationError,
    is_blank,
    normalize_enum,
    normalize_trade,
    parse_bool,
    parse_date,
    parse_datetime,
    parse_decimal,
    parse_int,
    parse_list,
)

log = logging.getLogger("buildsignal.ingestion")

NON_BUSINESS_FIELDS = {"source_revision", "source_timestamp"}


@dataclass
class RowError:
    row_number: int
    locator: str
    field: str | None
    code: str
    message: str
    value_preview: str | None = None  # shown in preview only; never persisted or logged

    def as_dict(self, include_value: bool = True) -> dict[str, Any]:
        d = {
            "row_number": self.row_number,
            "locator": self.locator,
            "field": self.field,
            "code": self.code,
            "message": self.message,
        }
        if include_value:
            d["value_preview"] = self.value_preview
        return d


@dataclass
class AnalyzedRow:
    row: ParsedRow
    key: str | None
    payload: dict[str, Any]
    raw: dict[str, str]
    field_map: dict[str, str]
    revision: int
    timestamp: datetime | None
    payload_sha: str
    outcome: str = "REJECTED"
    errors: list[RowError] = field(default_factory=list)


@dataclass
class Analysis:
    record_type: str
    filename: str
    ext: str
    sha256: str
    size: int
    source_system: str
    mapping: HeaderMapping
    rows: list[AnalyzedRow]
    file_errors: list[str]
    already_imported_file_id: int | None

    def counts(self) -> dict[str, int]:
        out = {k: 0 for k in ("NEW", "UPDATE", "UNCHANGED", "CONFLICT", "STALE", "REJECTED")}
        for r in self.rows:
            out[r.outcome] += 1
        return out


def _preview(value: str) -> str:
    return value if len(value) <= 40 else value[:37] + "..."


def _convert(spec_field: FieldSpec, value: str) -> Any:
    kind = spec_field.kind
    if kind == "text":
        return value.strip()
    if kind == "trade":
        return normalize_trade(value)
    if kind == "date":
        return parse_date(value)
    if kind == "datetime":
        return parse_datetime(value)
    if kind == "int":
        return parse_int(value)
    if kind == "decimal":
        return parse_decimal(value)
    if kind == "bool":
        return parse_bool(value)
    if kind == "enum":
        return normalize_enum(spec_field.enum or "", value)
    if kind == "list":
        return parse_list(value)
    raise ValueError(kind)


def _row_key(spec: RecordTypeSpec, payload: dict[str, Any]) -> str | None:
    parts = [payload.get(k) for k in spec.key_fields]
    if any(is_blank(p) for p in parts):
        return None
    return "->".join(str(p) for p in parts)


def normalize_row(spec: RecordTypeSpec, mapping: HeaderMapping, row: ParsedRow) -> AnalyzedRow:
    payload: dict[str, Any] = {}
    field_map: dict[str, str] = {}
    errors: list[RowError] = []
    raw = {h: row.values.get(h, "") for h in mapping.mapped}
    for header, canonical in mapping.mapped.items():
        spec_field = spec.field(canonical)
        value = row.values.get(header, "")
        field_map[canonical] = header
        if is_blank(value):
            if spec_field.required:
                errors.append(
                    RowError(
                        row.row_number,
                        row.locator,
                        header,
                        "REQUIRED_FIELD_MISSING",
                        f"Required field '{header}' is empty.",
                    )
                )
            payload[canonical] = [] if spec_field.kind == "list" else None
            continue
        try:
            payload[canonical] = _convert(spec_field, value)
        except NormalizationError as exc:
            errors.append(
                RowError(row.row_number, row.locator, header, exc.code, f"'{header}' {exc.message}.", _preview(value))
            )
            payload[canonical] = None
    for f in spec.fields:  # columns absent from the file
        payload.setdefault(f.canonical, [] if f.kind == "list" else None)

    if spec.record_type == "submittals" and payload.get("revision") is not None:
        payload["source_revision"] = payload["revision"]
    if spec.record_type == "dependencies":
        if payload.get("dependency_type") is None:
            payload["dependency_type"] = "FS"
        if payload.get("predecessor") and payload.get("predecessor") == payload.get("successor"):
            errors.append(
                RowError(
                    row.row_number,
                    row.locator,
                    field_map.get("successor"),
                    "SELF_DEPENDENCY",
                    "An activity cannot depend on itself.",
                )
            )
    key = _row_key(spec, payload)
    business = {k: v for k, v in payload.items() if k not in NON_BUSINESS_FIELDS}
    return AnalyzedRow(
        row=row,
        key=key,
        payload=payload,
        raw=raw,
        field_map=field_map,
        revision=int(payload.get("source_revision") or 0),
        timestamp=payload.get("source_timestamp"),
        payload_sha=payload_hash(business),
        errors=errors,
    )


def _history(db: Session, project_id: int, record_type: str, key: str) -> list[SourceRecord]:
    return list(
        db.execute(
            select(SourceRecord)
            .where(
                SourceRecord.project_id == project_id,
                SourceRecord.record_type == record_type,
                SourceRecord.external_id == key,
            )
            .order_by(SourceRecord.id)
        ).scalars()
    )


def _classify(history: list[SourceRecord], row: AnalyzedRow, canonical_exists: bool) -> str:
    applied = [h for h in history if h.apply_status == "APPLIED"]
    current = applied[-1] if applied else None
    if current is None:
        return "UPDATE" if canonical_exists else "NEW"
    if row.revision > current.source_revision:
        return "UPDATE"
    if row.revision < current.source_revision:
        return "STALE"
    same_rev = [h for h in history if h.source_revision == row.revision]
    if any(h.payload_sha256 == row.payload_sha for h in same_rev):
        return "UNCHANGED"
    return "CONFLICT"


MODEL_FOR = {
    "activities": (Activity, "activity_code"),
    "rfis": (Rfi, "rfi_number"),
    "submittals": (Submittal, "submittal_number"),
    "materials": (Material, "material_code"),
    "deliveries": (Delivery, "delivery_code"),
    "inspections": (Inspection, "inspection_code"),
    "trade_partners": (TradePartner, "external_reference"),
}


def _canonical(db: Session, project_id: int, record_type: str, key: str):
    if record_type not in MODEL_FOR:
        return None
    model, col = MODEL_FOR[record_type]
    return db.execute(
        select(model).where(model.project_id == project_id, getattr(model, col) == key)
    ).scalar_one_or_none()


def analyze(
    db: Session, project: Project, record_type: str, content: bytes, filename: str, source_system: str | None = None
) -> Analysis:
    if record_type not in SPECS:
        raise ValidationFailedError(f"Unknown import category '{record_type}'.", code="unknown_record_type")
    settings = get_settings()
    spec = SPECS[record_type]
    ext = detect_extension(filename)
    validate_content(content, ext, settings.max_upload_bytes)
    table = parse_content(content, ext)
    mapping = map_headers(spec, table.headers)
    sha = sha256_hex(content)
    file_errors: list[str] = []
    if mapping.missing_required:
        labels = [spec.field(c).header for c in mapping.missing_required]
        file_errors.append("Missing required column(s): " + ", ".join(labels))
    if mapping.duplicate_targets:
        file_errors.append("More than one column maps to: " + ", ".join(mapping.duplicate_targets))
    if not table.rows:
        file_errors.append("The file contains no data rows.")
    existing = db.execute(
        select(SourceFile.id).where(
            SourceFile.project_id == project.id,
            SourceFile.sha256 == sha,
            SourceFile.record_type == record_type,
            SourceFile.import_status == "COMMITTED",
        )
    ).scalar_one_or_none()

    rows: list[AnalyzedRow] = []
    seen_keys: dict[str, int] = {}
    pending_by_key: dict[str, list[AnalyzedRow]] = {}
    for parsed in table.rows:
        ar = normalize_row(spec, mapping, parsed)
        if file_errors:
            ar.errors.insert(
                0, RowError(parsed.row_number, parsed.locator, None, "FILE_REJECTED", "File-level validation failed.")
            )
        if not ar.errors and ar.key is None:
            ar.errors.append(
                RowError(parsed.row_number, parsed.locator, None, "MISSING_KEY", "Record identifier is missing.")
            )
        if not ar.errors and ar.key in seen_keys:
            ar.errors.append(
                RowError(
                    parsed.row_number,
                    parsed.locator,
                    None,
                    "DUPLICATE_IN_FILE",
                    f"Duplicate identifier also present on row {seen_keys[ar.key]}; only the "
                    "first occurrence is accepted.",
                )
            )
        if ar.errors:
            ar.outcome = "REJECTED"
        else:
            seen_keys[ar.key] = parsed.row_number
            history = _history(db, project.id, record_type, ar.key)
            ar.outcome = _classify(history, ar, _canonical(db, project.id, record_type, ar.key) is not None)
            pending_by_key.setdefault(ar.key, []).append(ar)
        rows.append(ar)
    return Analysis(
        record_type,
        safe_display_name(filename),
        ext,
        sha,
        len(content),
        source_system or spec.default_source_system,
        mapping,
        rows,
        file_errors,
        existing,
    )


def analysis_to_preview(analysis: Analysis, token: str | None, sample: int = 200) -> dict[str, Any]:
    errors = [e.as_dict() for r in analysis.rows for e in r.errors]
    return {
        "preview_token": token,
        "record_type": analysis.record_type,
        "filename": analysis.filename,
        "file_type": analysis.ext,
        "sha256": analysis.sha256,
        "file_size": analysis.size,
        "source_system": analysis.source_system,
        "already_imported": analysis.already_imported_file_id is not None,
        "existing_import_id": analysis.already_imported_file_id,
        "header_mapping": analysis.mapping.as_dict(),
        "file_errors": analysis.file_errors,
        "counts": analysis.counts(),
        "records_read": len(analysis.rows),
        "can_commit": not analysis.file_errors and any(r.outcome != "REJECTED" for r in analysis.rows),
        "rows": [
            {
                "row_number": r.row.row_number,
                "locator": r.row.locator,
                "key": r.key,
                "outcome": r.outcome,
                "revision": r.revision,
                "errors": [e.as_dict() for e in r.errors],
            }
            for r in analysis.rows[:sample]
        ],
        "errors": errors[:500],
    }


# ----------------------------------------------------------------------------------------------- apply


def _set(obj: Any, payload: dict[str, Any], fields: list[str]) -> None:
    for f in fields:
        setattr(obj, f, payload.get(f))


def _declare(
    db: Session,
    project_id: int,
    sr: SourceRecord,
    from_type: str,
    from_key: str,
    to_type: str,
    values: list[str] | str | None,
    field_name: str,
    attributes: dict | None = None,
) -> None:
    if values is None:
        return
    for v in [values] if isinstance(values, str) else values:
        if is_blank(v):
            continue
        db.add(
            DeclaredReference(
                project_id=project_id,
                source_record_id=sr.id,
                from_type=from_type,
                from_key=from_key,
                to_type=to_type,
                to_value=str(v).strip(),
                field_name=field_name,
                attributes_json=canonical_json(attributes or {}),
            )
        )


def _apply(db: Session, project_id: int, record_type: str, ar: AnalyzedRow, sr: SourceRecord) -> None:
    p = ar.payload
    fm = ar.field_map
    existing = _canonical(db, project_id, record_type, ar.key)
    # Declared references for this record are replaced by the newly applied version.
    db.query(DeclaredReference).filter(
        DeclaredReference.project_id == project_id,
        DeclaredReference.from_type == record_type,
        DeclaredReference.from_key == ar.key,
    ).delete(synchronize_session=False)

    if record_type == "activities":
        obj = existing or Activity(project_id=project_id, activity_code=ar.key)
        _set(
            obj,
            p,
            [
                "description",
                "trade_type",
                "planned_start",
                "planned_finish",
                "actual_start",
                "actual_finish",
                "status",
                "external_schedule_id",
            ],
        )
        obj.priority = p.get("priority") or "NORMAL"
        # Foreign keys are derived by the entity resolver from declared references.
        obj.work_area_id = obj.trade_partner_id = obj.owner_id = None
        _declare(
            db, project_id, sr, record_type, ar.key, "WORK_AREA", p.get("area_code"), fm.get("area_code", "Area Code")
        )
        _declare(
            db,
            project_id,
            sr,
            record_type,
            ar.key,
            "TRADE_PARTNER",
            p.get("trade_partner_code"),
            fm.get("trade_partner_code", "Company"),
        )
        _declare(
            db, project_id, sr, record_type, ar.key, "USER", p.get("owner_email"), fm.get("owner_email", "Owner Email")
        )
        _declare(
            db,
            project_id,
            sr,
            record_type,
            ar.key,
            "RFI",
            p.get("constraint_rfis"),
            fm.get("constraint_rfis", "Constraint RFIs"),
        )
    elif record_type == "rfis":
        obj = existing or Rfi(project_id=project_id, rfi_number=ar.key)
        _set(
            obj,
            p,
            [
                "subject",
                "description",
                "status",
                "priority",
                "submitted_date",
                "due_date",
                "response_date",
                "responsible_party",
                "external_reference",
            ],
        )
        obj.blocks_work = bool(p.get("blocks_work"))
        _declare(
            db,
            project_id,
            sr,
            record_type,
            ar.key,
            "ACTIVITY",
            p.get("related_activities"),
            fm.get("related_activities", "Related Activities"),
        )
    elif record_type == "submittals":
        obj = existing or Submittal(project_id=project_id, submittal_number=ar.key)
        _set(
            obj,
            p,
            [
                "title",
                "specification_section",
                "revision",
                "status",
                "submitted_date",
                "required_date",
                "review_date",
                "reviewer",
                "external_reference",
            ],
        )
        _declare(
            db,
            project_id,
            sr,
            record_type,
            ar.key,
            "ACTIVITY",
            p.get("related_activities"),
            fm.get("related_activities", "Related Activities"),
        )
    elif record_type == "materials":
        obj = existing or Material(project_id=project_id, material_code=ar.key)
        _set(
            obj,
            p,
            [
                "description",
                "supplier",
                "quantity",
                "unit",
                "required_date",
                "criticality",
                "submittal_number",
                "submittal_revision",
                "external_reference",
            ],
        )
        _declare(
            db,
            project_id,
            sr,
            record_type,
            ar.key,
            "ACTIVITY",
            p.get("related_activities"),
            fm.get("related_activities", "Related Activities"),
        )
    elif record_type == "deliveries":
        obj = existing or Delivery(project_id=project_id, delivery_code=ar.key)
        _set(
            obj,
            p,
            [
                "expected_delivery_date",
                "actual_delivery_date",
                "delivery_status",
                "quantity_received",
                "delivery_reference",
            ],
        )
        obj.material_id = None
        _declare(
            db,
            project_id,
            sr,
            record_type,
            ar.key,
            "MATERIAL",
            p.get("material_ref"),
            fm.get("material_ref", "Material Ref"),
        )
    elif record_type == "inspections":
        obj = existing or Inspection(project_id=project_id, inspection_code=ar.key)
        _set(
            obj,
            p,
            ["inspection_type", "required_date", "scheduled_date", "completed_date", "status", "result", "inspector"],
        )
        obj.work_area_id = None
        _declare(
            db, project_id, sr, record_type, ar.key, "WORK_AREA", p.get("area_code"), fm.get("area_code", "Area Code")
        )
        _declare(
            db,
            project_id,
            sr,
            record_type,
            ar.key,
            "ACTIVITY",
            p.get("related_activities"),
            fm.get("related_activities", "Related Activities"),
        )
    elif record_type == "trade_partners":
        obj = existing or TradePartner(project_id=project_id, external_reference=ar.key)
        _set(obj, p, ["company_name", "trade_type", "status"])
    elif record_type == "dependencies":
        _declare(
            db,
            project_id,
            sr,
            record_type,
            ar.key,
            "DEPENDENCY",
            p.get("successor"),
            fm.get("successor", "Successor"),
            {
                "predecessor": p.get("predecessor"),
                "successor": p.get("successor"),
                "dependency_type": p.get("dependency_type") or "FS",
                "predecessor_field": fm.get("predecessor", "Predecessor"),
            },
        )
        return
    else:  # pragma: no cover
        raise ValueError(record_type)
    obj.source_record_id = sr.id
    db.add(obj)
    db.flush()


@dataclass
class CommitResult:
    source_file: SourceFile
    idempotent: bool
    counts: dict[str, int]
    assessment_run_id: int | None
    resolution: dict[str, Any] | None


def _store_file(content: bytes, project: Project, ext: str) -> str:
    settings = get_settings()
    target_dir = Path(settings.upload_dir) / project.project_code
    target_dir.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4().hex}.{ext}"  # server-generated name; client filename is never used as a path
    (target_dir / stored).write_bytes(content)
    return stored


def commit_content(
    db: Session,
    project: Project,
    record_type: str,
    content: bytes,
    filename: str,
    *,
    actor: str,
    source_system: str | None = None,
    recalculate: bool = True,
    store_file: bool = True,
    reference_date=None,
) -> CommitResult:
    analysis = analyze(db, project, record_type, content, filename, source_system)
    if analysis.already_imported_file_id is not None:
        sf = db.get(SourceFile, analysis.already_imported_file_id)
        return CommitResult(sf, True, json.loads(sf.outcome_counts_json or "{}"), None, None)
    if analysis.file_errors:
        raise ValidationFailedError(
            "The file failed validation: " + "; ".join(analysis.file_errors), code="import_rejected"
        )
    accepted = [r for r in analysis.rows if r.outcome != "REJECTED"]
    if not accepted:
        raise ValidationFailedError("No rows passed validation; nothing was imported.", code="import_rejected")

    from app.services.entity_resolution.resolver import resolve_project
    from app.services.readiness_engine.engine import run_assessment

    stored_name = _store_file(content, project, analysis.ext) if store_file else "(not stored: evaluation run)"
    try:
        batch_no = (
            db.execute(select(func.max(ImportBatch.batch_number)).where(ImportBatch.project_id == project.id)).scalar()
            or 0
        ) + 1
        batch = ImportBatch(project_id=project.id, batch_number=batch_no, status="PROCESSING")
        db.add(batch)
        db.flush()
        counts = analysis.counts()
        sf = SourceFile(
            project_id=project.id,
            import_batch_id=batch.id,
            record_type=record_type,
            original_filename=analysis.filename,
            stored_filename=stored_name,
            file_type=analysis.ext,
            sha256=analysis.sha256,
            file_size=analysis.size,
            import_status="COMMITTED",
            imported_by=actor,
            source_system=analysis.source_system,
            records_read=len(analysis.rows),
            records_accepted=len(accepted),
            records_rejected=counts["REJECTED"],
            header_mapping_json=canonical_json(analysis.mapping.as_dict()),
            outcome_counts_json=canonical_json(counts),
        )
        db.add(sf)
        db.flush()
        for ar in analysis.rows:
            if ar.outcome == "REJECTED":
                for e in ar.errors:
                    db.add(
                        ImportRowError(
                            source_file_id=sf.id,
                            row_number=e.row_number,
                            source_locator=e.locator,
                            field_name=e.field,
                            error_code=e.code,
                            message=e.message,
                        )
                    )
                continue
            # Re-classify at write time (earlier rows in this file may have changed the picture).
            history = _history(db, project.id, record_type, ar.key)
            outcome = _classify(history, ar, _canonical(db, project.id, record_type, ar.key) is not None)
            ar.outcome = outcome
            sr = SourceRecord(
                project_id=project.id,
                source_file_id=sf.id,
                source_system=analysis.source_system,
                external_id=ar.key,
                record_type=record_type,
                original_row_number=ar.row.row_number,
                source_locator=ar.row.locator,
                raw_payload_json=canonical_json(ar.raw),
                normalized_payload_json=canonical_json(ar.payload),
                field_map_json=canonical_json(ar.field_map),
                payload_sha256=ar.payload_sha,
                source_revision=ar.revision,
                source_timestamp=ar.timestamp,
                apply_status="APPLIED" if outcome in ("NEW", "UPDATE") else outcome,
            )
            db.add(sr)
            db.flush()
            if outcome in ("NEW", "UPDATE"):
                for h in history:
                    if h.apply_status == "APPLIED":
                        h.apply_status = "SUPERSEDED"
                _apply(db, project.id, record_type, ar, sr)
        final_counts = analysis.counts()
        sf.outcome_counts_json = canonical_json(final_counts)
        batch.status = "COMPLETED"
        batch.completed_at = utcnow()
        batch.records_processed = len(analysis.rows)
        batch.records_rejected = final_counts["REJECTED"]
        batch.error_summary = f"{final_counts['REJECTED']} row(s) rejected" if final_counts["REJECTED"] else None
        resolution = resolve_project(db, project.id)
        append_event(
            db,
            actor=actor,
            action="IMPORT_COMMITTED",
            entity_type="source_file",
            entity_id=sf.id,
            payload={
                "project_id": project.id,
                "record_type": record_type,
                "sha256": analysis.sha256,
                "filename": analysis.filename,
                "source_system": analysis.source_system,
                "counts": final_counts,
                "batch_number": batch_no,
            },
        )
        run_id = None
        if recalculate:
            run = run_assessment(
                db, project.id, trigger=f"IMPORT:{record_type}", actor=actor, reference_date=reference_date
            )
            run_id = run.id
        db.commit()
        log.info(
            "Import committed project=%s type=%s file_id=%s sha=%s counts=%s",
            project.project_code,
            record_type,
            sf.id,
            analysis.sha256[:12],
            final_counts,
        )
        return CommitResult(sf, False, final_counts, run_id, resolution)
    except Exception as exc:
        db.rollback()
        log.error(
            "Import rolled back project=%s type=%s sha=%s error=%s",
            project.project_code,
            record_type,
            analysis.sha256[:12],
            type(exc).__name__,
        )
        _record_failure(db, project.id, record_type, analysis, actor, stored_name)
        if isinstance(exc, AppError):
            raise
        raise AppError(
            "The import failed and all changes were rolled back.", code="import_failed", status_code=500
        ) from exc


def _record_failure(
    s: Session, project_id: int, record_type: str, analysis: Analysis, actor: str, stored_name: str
) -> None:
    try:
        s.add(
            SourceFile(
                project_id=project_id,
                record_type=record_type,
                original_filename=analysis.filename,
                stored_filename=stored_name,
                file_type=analysis.ext,
                sha256=analysis.sha256,
                file_size=analysis.size,
                import_status="FAILED",
                imported_by=actor,
                source_system=analysis.source_system,
                records_read=len(analysis.rows),
            )
        )
        s.commit()
    except Exception:  # noqa: BLE001 - failure bookkeeping must never mask the original error
        s.rollback()


# ------------------------------------------------------------------------------------------- staging


def _staging_dir() -> Path:
    d = Path(get_settings().upload_dir) / "_staging"
    d.mkdir(parents=True, exist_ok=True)
    return d


def stage_upload(project_id: int, record_type: str, content: bytes, filename: str, source_system: str) -> str:
    token = uuid.uuid4().hex
    ext = detect_extension(filename)
    d = _staging_dir()
    (d / f"{token}.{ext}").write_bytes(content)
    (d / f"{token}.json").write_text(
        json.dumps(
            {
                "project_id": project_id,
                "record_type": record_type,
                "filename": safe_display_name(filename),
                "ext": ext,
                "sha256": sha256_hex(content),
                "source_system": source_system,
            }
        )
    )
    return token


def load_staged(token: str) -> tuple[dict[str, Any], bytes]:
    if not token.isalnum() or len(token) != 32:
        raise ValidationFailedError("Invalid preview token.", code="invalid_token")
    d = _staging_dir()
    meta_path = d / f"{token}.json"
    if not meta_path.exists():
        raise NotFoundError("Preview not found or expired; upload the file again.")
    meta = json.loads(meta_path.read_text())
    content = (d / f"{token}.{meta['ext']}").read_bytes()
    if sha256_hex(content) != meta["sha256"]:
        raise ValidationFailedError("Staged file integrity check failed.", code="integrity_error")
    return meta, content


def discard_staged(token: str) -> None:
    d = _staging_dir()
    for p in d.glob(f"{token}.*"):
        p.unlink(missing_ok=True)
