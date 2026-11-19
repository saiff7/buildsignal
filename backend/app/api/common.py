"""Shared API helpers: lookups, pagination and serialisation."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import (
    Activity,
    Finding,
    FindingEvidence,
    Project,
    ReviewAction,
    SourceRecord,
    TradePartner,
    User,
    WorkArea,
)
from app.schemas.common import EvidenceOut, FindingOut, ReviewActionOut

DISCLAIMER = (
    "Administrative coordination signal only. BuildSignal does not authorize construction work, establish "
    "safety, verify field conditions or replace professional judgment."
)


def get_or_404(db: Session, model, ident: int, label: str):
    obj = db.get(model, ident)
    if obj is None:
        raise NotFoundError(f"{label} {ident} not found.")
    return obj


def project_or_404(db: Session, project_id: int) -> Project:
    return get_or_404(db, Project, project_id, "Project")


def paginate(db: Session, stmt: Select, page: int, page_size: int) -> tuple[list[Any], int]:
    total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return list(rows), total


def user_names(db: Session) -> dict[int, str]:
    return {u.id: u.display_name for u in db.execute(select(User)).scalars()}


def finding_out(
    db: Session,
    f: Finding,
    names: dict[int, str] | None = None,
    acts: dict[int, Activity] | None = None,
    tps: dict[int, TradePartner] | None = None,
) -> FindingOut:
    names = names if names is not None else user_names(db)
    a = (
        (acts or {}).get(f.activity_id)
        if acts is not None
        else (db.get(Activity, f.activity_id) if f.activity_id else None)
    )
    tp = None
    if a and a.trade_partner_id:
        tp = (tps or {}).get(a.trade_partner_id) if tps is not None else db.get(TradePartner, a.trade_partner_id)
    out = FindingOut.model_validate(f)
    out.activity_code = a.activity_code if a else None
    out.activity_description = a.description if a else None
    out.assigned_owner_name = names.get(f.assigned_owner_id) if f.assigned_owner_id else None
    out.responsible_company = tp.company_name if tp else None
    out.evidence_count = len(f.evidence)
    return out


def evidence_out(db: Session, e: FindingEvidence) -> EvidenceOut:
    out = EvidenceOut.model_validate(e)
    if e.source_record_id:
        sr = db.get(SourceRecord, e.source_record_id)
        if sr:
            out.source_filename = sr.source_file.original_filename
            out.source_system = sr.source_system
            out.source_locator = sr.source_locator
            out.external_id = sr.external_id
            out.source_revision = sr.source_revision
            out.imported_at = sr.source_file.imported_at
    return out


def review_out(db: Session, ra: ReviewAction, names: dict[int, str]) -> ReviewActionOut:
    out = ReviewActionOut.model_validate(ra)
    out.reviewer_name = (
        names.get(ra.reviewer_id) if ra.reviewer_id else ("BuildSignal (system)" if ra.actor == "system" else None)
    )
    out.assigned_owner_name = names.get(ra.assigned_owner_id) if ra.assigned_owner_id else None
    f = db.get(Finding, ra.finding_id)
    if f:
        out.finding_title = f.title
        if f.activity_id:
            a = db.get(Activity, f.activity_id)
            out.activity_code = a.activity_code if a else None
    return out


def provenance(db: Session, source_record_id: int | None) -> dict[str, Any] | None:
    if not source_record_id:
        return None
    sr = db.get(SourceRecord, source_record_id)
    if sr is None:
        return None
    return {
        "source_record_id": sr.id,
        "source_filename": sr.source_file.original_filename,
        "source_file_id": sr.source_file_id,
        "source_system": sr.source_system,
        "external_id": sr.external_id,
        "record_type": sr.record_type,
        "row_number": sr.original_row_number,
        "locator": sr.source_locator,
        "source_revision": sr.source_revision,
        "source_timestamp": sr.source_timestamp.isoformat() if sr.source_timestamp else None,
        "imported_at": sr.source_file.imported_at.isoformat(),
        "import_batch_id": sr.source_file.import_batch_id,
        "payload_sha256": sr.payload_sha256,
        "file_sha256": sr.source_file.sha256,
        "apply_status": sr.apply_status,
        "raw_payload": json.loads(sr.raw_payload_json),
    }


def activity_summary(
    a: Activity, areas: dict[int, WorkArea], tps: dict[int, TradePartner], names: dict[int, str]
) -> dict:
    wa = areas.get(a.work_area_id) if a.work_area_id else None
    tp = tps.get(a.trade_partner_id) if a.trade_partner_id else None
    return {
        "id": a.id,
        "activity_code": a.activity_code,
        "description": a.description,
        "trade_type": a.trade_type,
        "work_area_id": a.work_area_id,
        "work_area_code": wa.area_code if wa else None,
        "work_area_name": wa.name if wa else None,
        "floor": wa.floor if wa else None,
        "zone": wa.zone if wa else None,
        "trade_partner_id": a.trade_partner_id,
        "responsible_company": tp.company_name if tp else None,
        "trade_partner_status": tp.status if tp else None,
        "owner_id": a.owner_id,
        "owner_name": names.get(a.owner_id) if a.owner_id else None,
        "planned_start": a.planned_start.isoformat() if a.planned_start else None,
        "planned_finish": a.planned_finish.isoformat() if a.planned_finish else None,
        "actual_start": a.actual_start.isoformat() if a.actual_start else None,
        "actual_finish": a.actual_finish.isoformat() if a.actual_finish else None,
        "status": a.status,
        "priority": a.priority,
        "external_schedule_id": a.external_schedule_id,
        "readiness_status": a.readiness_status,
        "readiness_assessed_at": a.readiness_assessed_at.isoformat() if a.readiness_assessed_at else None,
    }
