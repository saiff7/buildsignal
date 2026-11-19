"""Activities, activity readiness detail and the three-week lookahead."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import (
    DISCLAIMER,
    activity_summary,
    finding_out,
    get_or_404,
    project_or_404,
    provenance,
    review_out,
    user_names,
)
from app.config import get_settings
from app.core.exceptions import ValidationFailedError
from app.database import get_db
from app.models import (
    Activity,
    ActivityAssessment,
    ActivityDependency,
    ActivityInspection,
    ActivityMaterial,
    ActivityRfi,
    ActivitySubmittal,
    AssessmentRun,
    Delivery,
    Finding,
    Inspection,
    Material,
    RequirementProfile,
    ReviewAction,
    Rfi,
    Submittal,
    TradePartner,
    UnresolvedReference,
    WorkArea,
)
from app.services.readiness_engine.catalog import PRECEDENCE_TEXT

router = APIRouter(prefix="/api", tags=["activities"])
SORTS = {
    "planned_start": Activity.planned_start,
    "activity_code": Activity.activity_code,
    "readiness_status": Activity.readiness_status,
    "trade_type": Activity.trade_type,
}


def _lookups(db: Session, project_id: int):
    areas = {w.id: w for w in db.execute(select(WorkArea).where(WorkArea.project_id == project_id)).scalars()}
    tps = {t.id: t for t in db.execute(select(TradePartner).where(TradePartner.project_id == project_id)).scalars()}
    return areas, tps, user_names(db)


def _counts(db: Session, act_ids: list[int]) -> tuple[dict[int, int], dict[int, int]]:
    links: dict[int, int] = defaultdict(int)
    if act_ids:
        for model in (ActivityRfi, ActivitySubmittal, ActivityMaterial, ActivityInspection):
            for (aid,) in db.execute(select(model.activity_id).where(model.activity_id.in_(act_ids))).all():
                links[aid] += 1
    open_f: dict[int, int] = defaultdict(int)
    if act_ids:
        for (aid,) in db.execute(
            select(Finding.activity_id).where(
                Finding.activity_id.in_(act_ids),
                Finding.condition_active.is_(True),
                Finding.classification_effect != "INFORMATIONAL",
            )
        ).all():
            open_f[aid] += 1
    return links, open_f


@router.get("/projects/{project_id}/activities", summary="List activities with filters, search, sorting and pagination")
def list_activities(
    project_id: int,
    db: Session = Depends(get_db),
    readiness: str | None = None,
    trade: str | None = None,
    area: str | None = None,
    search: str | None = Query(None, max_length=100),
    sort: str = "planned_start",
    order: str = "asc",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    project_or_404(db, project_id)
    if sort not in SORTS:
        raise ValidationFailedError(f"sort must be one of {', '.join(SORTS)}")
    stmt = select(Activity).where(Activity.project_id == project_id)
    if readiness:
        stmt = (
            stmt.where(Activity.readiness_status.is_(None))
            if readiness == "NOT_ASSESSED"
            else stmt.where(Activity.readiness_status == readiness)
        )
    if trade:
        stmt = stmt.where(Activity.trade_type == trade)
    if area:
        stmt = stmt.join(WorkArea, WorkArea.id == Activity.work_area_id).where(WorkArea.area_code == area)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(or_(Activity.activity_code.ilike(like), Activity.description.ilike(like)))
    col = SORTS[sort]
    stmt = stmt.order_by(col.desc() if order == "desc" else col.asc(), Activity.activity_code)
    total = len(db.execute(stmt).scalars().all())
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    areas, tps, names = _lookups(db, project_id)
    links, open_f = _counts(db, [a.id for a in rows])
    items = [
        activity_summary(a, areas, tps, names) | {"linked_records": links[a.id], "open_findings": open_f[a.id]}
        for a in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/projects/{project_id}/lookahead", summary="Three-week lookahead of planned activities")
def lookahead(
    project_id: int,
    db: Session = Depends(get_db),
    start: date | None = None,
    end: date | None = None,
    trade: str | None = None,
    area: str | None = None,
    readiness: str | None = None,
    search: str | None = Query(None, max_length=100),
):
    project_or_404(db, project_id)
    s = get_settings()
    start = start or s.demo_reference_date
    end = end or start + timedelta(days=7 * s.lookahead_weeks - 1)
    if end < start or (end - start).days > 120:
        raise ValidationFailedError("Date range must be 0-120 days with end on or after start.")
    stmt = select(Activity).where(
        Activity.project_id == project_id,
        Activity.status != "COMPLETE",
        or_(Activity.planned_start.between(start, end), Activity.planned_start.is_(None)),
    )
    if trade:
        stmt = stmt.where(Activity.trade_type == trade)
    if readiness:
        stmt = stmt.where(Activity.readiness_status == readiness)
    rows = db.execute(stmt.order_by(Activity.planned_start, Activity.activity_code)).scalars().all()
    areas, tps, names = _lookups(db, project_id)
    if area:
        rows = [a for a in rows if a.work_area_id and areas[a.work_area_id].area_code == area]
    if search:
        q = search.lower()
        rows = [a for a in rows if q in a.activity_code.lower() or q in a.description.lower()]
    links, open_f = _counts(db, [a.id for a in rows])
    items = [
        activity_summary(a, areas, tps, names) | {"linked_records": links[a.id], "open_findings": open_f[a.id]}
        for a in rows
    ]
    dist: dict[str, int] = defaultdict(int)
    for it in items:
        dist[it["readiness_status"] or "NOT_ASSESSED"] += 1
    trades = sorted(
        {
            a.trade_type
            for a in db.execute(select(Activity).where(Activity.project_id == project_id)).scalars()
            if a.trade_type
        }
    )
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "reference_date": s.demo_reference_date.isoformat(),
        "items": items,
        "distribution": dict(dist),
        "disclaimer": DISCLAIMER,
        "filters": {"trades": trades, "areas": sorted(w.area_code for w in areas.values())},
    }


def _link_info(link) -> dict:
    return {
        "match_method": link.match_method,
        "confidence": link.confidence,
        "relationship_source": link.relationship_source,
        "declared_by_source_record_id": link.source_record_id,
    }


@router.get(
    "/activities/{activity_id}", summary="Activity detail with linked records, provenance, findings and history"
)
def get_activity(activity_id: int, db: Session = Depends(get_db)):
    a = get_or_404(db, Activity, activity_id, "Activity")
    areas, tps, names = _lookups(db, a.project_id)
    acts = {x.id: x for x in db.execute(select(Activity).where(Activity.project_id == a.project_id)).scalars()}

    def dep_rows(col_self, col_other):
        out = []
        for d in db.execute(select(ActivityDependency).where(col_self == a.id)).scalars():
            other = acts[getattr(d, col_other.key)]
            out.append(
                {
                    "activity_id": other.id,
                    "activity_code": other.activity_code,
                    "description": other.description,
                    "status": other.status,
                    "readiness_status": other.readiness_status,
                    "planned_start": other.planned_start.isoformat() if other.planned_start else None,
                    "planned_finish": other.planned_finish.isoformat() if other.planned_finish else None,
                    "dependency_type": d.dependency_type,
                    "relationship_source": d.relationship_source,
                }
            )
        return out

    rfis = [
        {
            "id": r.id,
            "rfi_number": r.rfi_number,
            "subject": r.subject,
            "status": r.status,
            "priority": r.priority,
            "due_date": r.due_date.isoformat() if r.due_date else None,
            "responsible_party": r.responsible_party,
            "blocks_work": r.blocks_work,
            "provenance": provenance(db, r.source_record_id),
            "link": _link_info(link),
        }
        for link, r in db.execute(
            select(ActivityRfi, Rfi).join(Rfi, Rfi.id == ActivityRfi.rfi_id).where(ActivityRfi.activity_id == a.id)
        ).all()
    ]
    subs = [
        {
            "id": s.id,
            "submittal_number": s.submittal_number,
            "title": s.title,
            "revision": s.revision,
            "status": s.status,
            "reviewer": s.reviewer,
            "required_date": s.required_date.isoformat() if s.required_date else None,
            "specification_section": s.specification_section,
            "provenance": provenance(db, s.source_record_id),
            "link": _link_info(link),
        }
        for link, s in db.execute(
            select(ActivitySubmittal, Submittal)
            .join(Submittal, Submittal.id == ActivitySubmittal.submittal_id)
            .where(ActivitySubmittal.activity_id == a.id)
        ).all()
    ]
    mats = []
    for link, m in db.execute(
        select(ActivityMaterial, Material)
        .join(Material, Material.id == ActivityMaterial.material_id)
        .where(ActivityMaterial.activity_id == a.id)
    ).all():
        dels = db.execute(
            select(Delivery).where(Delivery.material_id == m.id).order_by(Delivery.delivery_code)
        ).scalars()
        mats.append(
            {
                "id": m.id,
                "material_code": m.material_code,
                "description": m.description,
                "supplier": m.supplier,
                "quantity": m.quantity,
                "unit": m.unit,
                "required_date": m.required_date.isoformat() if m.required_date else None,
                "criticality": m.criticality,
                "external_reference": m.external_reference,
                "submittal_number": m.submittal_number,
                "submittal_revision": m.submittal_revision,
                "provenance": provenance(db, m.source_record_id),
                "link": _link_info(link),
                "deliveries": [
                    {
                        "id": d.id,
                        "delivery_code": d.delivery_code,
                        "status": d.delivery_status,
                        "expected_delivery_date": d.expected_delivery_date.isoformat()
                        if d.expected_delivery_date
                        else None,
                        "actual_delivery_date": d.actual_delivery_date.isoformat() if d.actual_delivery_date else None,
                        "quantity_received": d.quantity_received,
                        "delivery_reference": d.delivery_reference,
                        "provenance": provenance(db, d.source_record_id),
                    }
                    for d in dels
                ],
            }
        )
    insps = [
        {
            "id": i.id,
            "inspection_code": i.inspection_code,
            "inspection_type": i.inspection_type,
            "status": i.status,
            "result": i.result,
            "required_date": i.required_date.isoformat() if i.required_date else None,
            "scheduled_date": i.scheduled_date.isoformat() if i.scheduled_date else None,
            "completed_date": i.completed_date.isoformat() if i.completed_date else None,
            "inspector": i.inspector,
            "work_area_code": areas[i.work_area_id].area_code if i.work_area_id else None,
            "provenance": provenance(db, i.source_record_id),
            "link": _link_info(link),
        }
        for link, i in db.execute(
            select(ActivityInspection, Inspection)
            .join(Inspection, Inspection.id == ActivityInspection.inspection_id)
            .where(ActivityInspection.activity_id == a.id)
        ).all()
    ]
    findings = (
        db.execute(
            select(Finding).where(Finding.activity_id == a.id).order_by(Finding.condition_active.desc(), Finding.id)
        )
        .scalars()
        .all()
    )
    fids = [f.id for f in findings]
    reviews = (
        db.execute(
            select(ReviewAction).where(ReviewAction.finding_id.in_(fids)).order_by(ReviewAction.created_at.desc())
        )
        .scalars()
        .all()
        if fids
        else []
    )
    unresolved = [
        {"to_type": u.to_type, "to_value": u.to_value, "field_name": u.field_name, "reason": u.reason}
        for u in db.execute(
            select(UnresolvedReference).where(
                UnresolvedReference.project_id == a.project_id,
                UnresolvedReference.from_type == "activities",
                UnresolvedReference.from_key == a.activity_code,
            )
        ).scalars()
    ]
    profile = db.execute(
        select(RequirementProfile).where(
            RequirementProfile.project_id == a.project_id, RequirementProfile.trade_type == (a.trade_type or "")
        )
    ).scalar_one_or_none()
    return {
        "activity": activity_summary(a, areas, tps, names),
        "provenance": provenance(db, a.source_record_id),
        "requirement_profile": None
        if profile is None
        else {
            "trade_type": profile.trade_type,
            "version": profile.version,
            "requires_submittal": profile.requires_submittal,
            "requires_material": profile.requires_material,
            "requires_inspection": profile.requires_inspection,
            "requires_owner": profile.requires_owner,
            "requires_trade_partner": profile.requires_trade_partner,
            "requires_work_area": profile.requires_work_area,
        },
        "predecessors": dep_rows(ActivityDependency.successor_activity_id, ActivityDependency.predecessor_activity_id),
        "successors": dep_rows(ActivityDependency.predecessor_activity_id, ActivityDependency.successor_activity_id),
        "rfis": rfis,
        "submittals": subs,
        "materials": mats,
        "inspections": insps,
        "unresolved_references": unresolved,
        "findings": [finding_out(db, f, names).model_dump(mode="json") for f in findings],
        "review_history": [review_out(db, r, names).model_dump(mode="json") for r in reviews],
        "readiness": readiness(activity_id, db),
        "disclaimer": DISCLAIMER,
    }


@router.get("/activities/{activity_id}/readiness", summary="Classification, reasoning and preserved assessment history")
def readiness(activity_id: int, db: Session = Depends(get_db)):
    a = get_or_404(db, Activity, activity_id, "Activity")
    rows = db.execute(
        select(ActivityAssessment, AssessmentRun)
        .join(AssessmentRun, AssessmentRun.id == ActivityAssessment.assessment_run_id)
        .where(ActivityAssessment.activity_id == a.id)
        .order_by(ActivityAssessment.id.desc())
    ).all()
    history = []
    for aa, run in rows:
        r = json.loads(aa.reasoning_json)
        history.append(
            {
                "assessment_id": aa.id,
                "run_id": run.id,
                "trigger": run.trigger,
                "assessed_at": aa.assessed_at.isoformat(),
                "classification": aa.classification,
                "summary": r.get("summary"),
                "rule_codes": sorted({f["rule_code"] for f in r.get("findings", [])}),
                "rule_set_hash": run.rule_set_hash[:12],
            }
        )
    latest = json.loads(rows[0][0].reasoning_json) if rows else None
    changes = []
    for newer, older in zip(history, history[1:], strict=False):
        if newer["classification"] != older["classification"] or newer["rule_codes"] != older["rule_codes"]:
            changes.append(
                {
                    "run_id": newer["run_id"],
                    "trigger": newer["trigger"],
                    "from": older["classification"],
                    "to": newer["classification"],
                    "added_rules": sorted(set(newer["rule_codes"]) - set(older["rule_codes"])),
                    "removed_rules": sorted(set(older["rule_codes"]) - set(newer["rule_codes"])),
                }
            )
    return {
        "activity_id": a.id,
        "activity_code": a.activity_code,
        "classification": a.readiness_status,
        "assessable": a.status != "COMPLETE",
        "precedence": PRECEDENCE_TEXT,
        "latest_reasoning": latest,
        "history": history,
        "changes": changes,
        "disclaimer": DISCLAIMER,
    }
