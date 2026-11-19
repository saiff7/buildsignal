"""Import workflow: templates, preview, commit and history."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import get_or_404, project_or_404
from app.config import get_settings
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.core.permissions import IMPORT, actor_label, require
from app.database import get_db
from app.models import ImportBatch, ImportRowError, SourceFile, SourceRecord, User
from app.schemas.common import ImportCommitRequest
from app.services.ingestion import pipeline
from app.services.ingestion.templates import SPECS, spec_as_dict, template_csv
from app.services.reporting.exports import to_csv

router = APIRouter(prefix="/api", tags=["imports"])


def _file_out(sf: SourceFile, batch: ImportBatch | None = None) -> dict:
    return {
        "id": sf.id,
        "project_id": sf.project_id,
        "record_type": sf.record_type,
        "original_filename": sf.original_filename,
        "file_type": sf.file_type,
        "sha256": sf.sha256,
        "file_size": sf.file_size,
        "imported_at": sf.imported_at.isoformat(),
        "import_status": sf.import_status,
        "imported_by": sf.imported_by,
        "source_system": sf.source_system,
        "records_read": sf.records_read,
        "records_accepted": sf.records_accepted,
        "records_rejected": sf.records_rejected,
        "outcome_counts": json.loads(sf.outcome_counts_json or "{}"),
        "batch_number": batch.batch_number if batch else None,
    }


@router.get("/imports/specs", summary="Source-to-canonical mapping specifications for every import category")
def import_specs():
    return {
        "max_upload_mb": get_settings().max_upload_mb,
        "accepted_types": ["csv", "json", "xlsx"],
        "categories": [spec_as_dict(s) for s in SPECS.values()],
    }


@router.get(
    "/imports/templates/{record_type}", response_class=PlainTextResponse, summary="Download a CSV import template"
)
def import_template(record_type: str):
    if record_type not in SPECS:
        raise NotFoundError(f"Unknown import category '{record_type}'.")
    return PlainTextResponse(
        template_csv(record_type),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="buildsignal_{record_type}_template.csv"'},
    )


@router.post(
    "/projects/{project_id}/imports/preview", summary="Validate a file and preview the import (no changes made)"
)
async def preview(
    project_id: int,
    record_type: str = Form(...),
    file: UploadFile = File(...),
    source_system: str | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(require(IMPORT)),
):
    project = project_or_404(db, project_id)
    if source_system and (len(source_system) > 64 or not source_system.replace("_", "").isalnum()):
        raise ValidationFailedError("source_system must be letters, digits or underscores (max 64).")
    limit = get_settings().max_upload_bytes
    content = await file.read(limit + 1)
    analysis = pipeline.analyze(db, project, record_type, content, file.filename or "upload", source_system)
    token = pipeline.stage_upload(project.id, record_type, content, file.filename or "upload", analysis.source_system)
    return pipeline.analysis_to_preview(analysis, token)


@router.post("/projects/{project_id}/imports/commit", summary="Commit a previewed import and recalculate findings")
def commit(
    project_id: int, body: ImportCommitRequest, db: Session = Depends(get_db), user: User = Depends(require(IMPORT))
):
    project = project_or_404(db, project_id)
    meta, content = pipeline.load_staged(body.preview_token)
    if meta["project_id"] != project.id:
        raise ValidationFailedError("This preview belongs to a different project.")
    result = pipeline.commit_content(
        db,
        project,
        meta["record_type"],
        content,
        meta["filename"],
        actor=actor_label(user),
        source_system=meta["source_system"],
    )
    pipeline.discard_staged(body.preview_token)
    return {
        "import": _file_out(result.source_file),
        "idempotent": result.idempotent,
        "counts": result.counts,
        "assessment_run_id": result.assessment_run_id,
        "message": (
            "This exact file was already imported; nothing changed."
            if result.idempotent
            else "Import committed and readiness recalculated."
        ),
    }


@router.get("/projects/{project_id}/imports", summary="Import history")
def list_imports(
    project_id: int, db: Session = Depends(get_db), page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)
):
    project_or_404(db, project_id)
    stmt = (
        select(SourceFile, ImportBatch)
        .outerjoin(ImportBatch, ImportBatch.id == SourceFile.import_batch_id)
        .where(SourceFile.project_id == project_id)
        .order_by(SourceFile.id.desc())
    )
    total = db.execute(select(func.count()).select_from(SourceFile).where(SourceFile.project_id == project_id)).scalar()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_file_out(sf, b) for sf, b in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/imports/{import_id}", summary="Import detail with rejected rows and stored source records")
def get_import(import_id: int, db: Session = Depends(get_db)):
    sf = get_or_404(db, SourceFile, import_id, "Import")
    batch = db.get(ImportBatch, sf.import_batch_id) if sf.import_batch_id else None
    errors = (
        db.execute(
            select(ImportRowError).where(ImportRowError.source_file_id == sf.id).order_by(ImportRowError.row_number)
        )
        .scalars()
        .all()
    )
    records = (
        db.execute(select(SourceRecord).where(SourceRecord.source_file_id == sf.id).order_by(SourceRecord.id))
        .scalars()
        .all()
    )
    return {
        "import": _file_out(sf, batch),
        "header_mapping": json.loads(sf.header_mapping_json or "{}"),
        "batch": None
        if batch is None
        else {
            "id": batch.id,
            "batch_number": batch.batch_number,
            "status": batch.status,
            "started_at": batch.started_at.isoformat(),
            "completed_at": batch.completed_at.isoformat() if batch.completed_at else None,
            "records_processed": batch.records_processed,
            "records_rejected": batch.records_rejected,
            "error_summary": batch.error_summary,
        },
        "rejected_rows": [
            {
                "row_number": e.row_number,
                "locator": e.source_locator,
                "field": e.field_name,
                "code": e.error_code,
                "message": e.message,
            }
            for e in errors
        ],
        "records": [
            {
                "id": r.id,
                "external_id": r.external_id,
                "locator": r.source_locator,
                "revision": r.source_revision,
                "apply_status": r.apply_status,
                "payload_sha256": r.payload_sha256,
                "source_timestamp": r.source_timestamp.isoformat() if r.source_timestamp else None,
            }
            for r in records
        ],
    }


@router.get("/imports/{import_id}/errors.csv", response_class=PlainTextResponse, summary="Rejected-row report (CSV)")
def import_errors_csv(import_id: int, db: Session = Depends(get_db)):
    sf = get_or_404(db, SourceFile, import_id, "Import")
    errors = (
        db.execute(
            select(ImportRowError).where(ImportRowError.source_file_id == sf.id).order_by(ImportRowError.row_number)
        )
        .scalars()
        .all()
    )
    body = to_csv(
        ["row_number", "locator", "field", "error_code", "message"],
        [[e.row_number, e.source_locator, e.field_name, e.error_code, e.message] for e in errors],
    )
    return PlainTextResponse(
        body,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="import_{sf.id}_rejected_rows.csv"'},
    )
