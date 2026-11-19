"""Findings, evidence and the human review workflow."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import (
    DISCLAIMER,
    evidence_out,
    finding_out,
    get_or_404,
    project_or_404,
    provenance,
    review_out,
    user_names,
)
from app.core.exceptions import ValidationFailedError
from app.core.permissions import current_user
from app.database import get_db
from app.models import Activity, Finding, ReviewAction, RuleVersion, TradePartner, User
from app.schemas.common import AssignRequest, CommentRequest, ReviewRequest
from app.services.findings.lifecycle import TRANSITIONS, apply_review
from app.services.readiness_engine.catalog import RULES
from app.services.reporting.exports import to_csv

router = APIRouter(prefix="/api", tags=["findings"])
SORTS = {
    "detection_timestamp": Finding.detection_timestamp,
    "severity": Finding.severity,
    "rule_code": Finding.rule_code,
    "status": Finding.status,
    "id": Finding.id,
}
SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


def _query(
    project_id: int,
    status: str | None,
    severity: str | None,
    category: str | None,
    effect: str | None,
    rule_code: str | None,
    activity_id: int | None,
    active: bool | None,
    unassigned: bool | None,
    owner_id: int | None,
    search: str | None,
):
    stmt = select(Finding).where(Finding.project_id == project_id)
    if status == "ACTIONABLE":
        stmt = stmt.where(Finding.status.in_(("OPEN", "ACKNOWLEDGED", "IN_PROGRESS", "REOPENED")))
    elif status:
        stmt = stmt.where(Finding.status.in_(status.split(",")))
    for col, val in (
        (Finding.severity, severity),
        (Finding.category, category),
        (Finding.classification_effect, effect),
        (Finding.rule_code, rule_code),
    ):
        if val:
            stmt = stmt.where(col.in_(val.split(",")))
    if activity_id is not None:
        stmt = stmt.where(Finding.activity_id == activity_id)
    if active is not None:
        stmt = stmt.where(Finding.condition_active.is_(active))
    if unassigned:
        stmt = stmt.where(Finding.assigned_owner_id.is_(None))
    if owner_id is not None:
        stmt = stmt.where(Finding.assigned_owner_id == owner_id)
    if search:
        like = f"%{search}%"
        stmt = stmt.outerjoin(Activity, Activity.id == Finding.activity_id).where(
            or_(Finding.title.ilike(like), Finding.rule_code.ilike(like), Activity.activity_code.ilike(like))
        )
    return stmt


@router.get("/projects/{project_id}/findings", summary="List findings with filters, search, sorting and pagination")
def list_findings(
    project_id: int,
    db: Session = Depends(get_db),
    status: str | None = None,
    severity: str | None = None,
    category: str | None = None,
    effect: str | None = None,
    rule_code: str | None = None,
    activity_id: int | None = None,
    active: bool | None = True,
    unassigned: bool | None = None,
    owner_id: int | None = None,
    search: str | None = Query(None, max_length=100),
    sort: str = "severity",
    order: str = "asc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    project_or_404(db, project_id)
    if sort not in SORTS:
        raise ValidationFailedError(f"sort must be one of {', '.join(SORTS)}")
    rows = (
        db.execute(
            _query(
                project_id,
                status,
                severity,
                category,
                effect,
                rule_code,
                activity_id,
                active,
                unassigned,
                owner_id,
                search,
            )
        )
        .scalars()
        .all()
    )
    if sort == "severity":
        rows.sort(key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.id), reverse=order == "desc")
    else:
        rows.sort(key=lambda f: (getattr(f, sort) is None, getattr(f, sort)), reverse=order == "desc")
    total = len(rows)
    page_rows = rows[(page - 1) * page_size : page * page_size]
    names = user_names(db)
    acts = {a.id: a for a in db.execute(select(Activity).where(Activity.project_id == project_id)).scalars()}
    tps = {t.id: t for t in db.execute(select(TradePartner).where(TradePartner.project_id == project_id)).scalars()}
    return {
        "items": [finding_out(db, f, names, acts, tps) for f in page_rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get(
    "/projects/{project_id}/findings/export.csv",
    response_class=PlainTextResponse,
    summary="Read-only findings report (CSV, formula-injection safe)",
)
def export_findings(project_id: int, db: Session = Depends(get_db), active: bool | None = True):
    project_or_404(db, project_id)
    rows = (
        db.execute(
            _query(project_id, None, None, None, None, None, None, active, None, None, None).order_by(Finding.id)
        )
        .scalars()
        .all()
    )
    names = user_names(db)
    acts = {a.id: a for a in db.execute(select(Activity).where(Activity.project_id == project_id)).scalars()}
    body = to_csv(
        [
            "finding_id",
            "activity",
            "rule_code",
            "rule_version",
            "category",
            "severity",
            "effect",
            "status",
            "condition_active",
            "title",
            "assigned_owner",
            "detected_at",
        ],
        [
            [
                f.id,
                acts[f.activity_id].activity_code if f.activity_id in acts else "PROJECT",
                f.rule_code,
                f.rule_version,
                f.category,
                f.severity,
                f.classification_effect,
                f.status,
                f.condition_active,
                f.title,
                names.get(f.assigned_owner_id, ""),
                f.detection_timestamp.isoformat(),
            ]
            for f in rows
        ],
    )
    return PlainTextResponse(
        body, media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="buildsignal_findings.csv"'}
    )


@router.get("/findings/{finding_id}", summary="Finding detail with evidence, rule version and review history")
def get_finding(finding_id: int, db: Session = Depends(get_db)):
    f = get_or_404(db, Finding, finding_id, "Finding")
    names = user_names(db)
    rd = RULES.get(f.rule_code)
    rv = db.execute(
        select(RuleVersion).where(RuleVersion.rule_code == f.rule_code, RuleVersion.version == f.rule_version)
    ).scalar_one_or_none()
    reviews = (
        db.execute(
            select(ReviewAction)
            .where(ReviewAction.finding_id == f.id)
            .order_by(ReviewAction.created_at.desc(), ReviewAction.id.desc())
        )
        .scalars()
        .all()
    )
    activity = db.get(Activity, f.activity_id) if f.activity_id else None
    allowed = sorted(TRANSITIONS.get(f.status, set()))
    return {
        "finding": finding_out(db, f, names).model_dump(mode="json"),
        "evidence": [evidence_out(db, e).model_dump(mode="json") for e in f.evidence],
        "input_record_ids": json.loads(f.input_record_ids_json or "[]"),
        "rule": None
        if rd is None
        else {
            "code": rd.code,
            "title": rd.title,
            "description": rd.description,
            "category": rd.category,
            "locked": rd.locked,
        },
        "rule_version": None
        if rv is None
        else {
            "version": rv.version,
            "configuration": json.loads(rv.configuration_json),
            "created_at": rv.created_at.isoformat(),
            "created_by": rv.created_by,
        },
        "activity": None
        if activity is None
        else {
            "id": activity.id,
            "activity_code": activity.activity_code,
            "description": activity.description,
            "readiness_status": activity.readiness_status,
            "provenance": provenance(db, activity.source_record_id),
        },
        "review_history": [review_out(db, r, names).model_dump(mode="json") for r in reviews],
        "allowed_transitions": allowed,
        "workflow_note": (
            "Workflow status records follow-up only. The activity's classification changes only when "
            "source data or versioned rule configuration changes."
        ),
        "disclaimer": DISCLAIMER,
    }


def _done(db: Session, f: Finding, ra) -> dict:
    db.commit()
    return {
        "finding": finding_out(db, f).model_dump(mode="json"),
        "review_action": review_out(db, ra, user_names(db)).model_dump(mode="json"),
    }


@router.post("/findings/{finding_id}/review", summary="Acknowledge, start progress, add a note or dismiss")
def review(
    finding_id: int, body: ReviewRequest, db: Session = Depends(get_db), user: User | None = Depends(current_user)
):
    f = get_or_404(db, Finding, finding_id, "Finding")
    return _done(db, f, apply_review(db, f, body.action, user, body.comment))


@router.post("/findings/{finding_id}/assign", summary="Assign an action owner")
def assign(
    finding_id: int, body: AssignRequest, db: Session = Depends(get_db), user: User | None = Depends(current_user)
):
    f = get_or_404(db, Finding, finding_id, "Finding")
    return _done(db, f, apply_review(db, f, "ASSIGN", user, body.comment, body.owner_id))


@router.post("/findings/{finding_id}/resolve", summary="Resolve with a documented disposition")
def resolve(
    finding_id: int, body: CommentRequest, db: Session = Depends(get_db), user: User | None = Depends(current_user)
):
    f = get_or_404(db, Finding, finding_id, "Finding")
    return _done(db, f, apply_review(db, f, "RESOLVE", user, body.comment))


@router.post("/findings/{finding_id}/reopen", summary="Reopen a resolved or dismissed finding")
def reopen(
    finding_id: int, body: CommentRequest, db: Session = Depends(get_db), user: User | None = Depends(current_user)
):
    f = get_or_404(db, Finding, finding_id, "Finding")
    return _done(db, f, apply_review(db, f, "REOPEN", user, body.comment))


@router.get("/projects/{project_id}/review-actions", summary="Recent review actions (human and system)")
def review_actions(
    project_id: int,
    db: Session = Depends(get_db),
    human_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    project_or_404(db, project_id)
    stmt = (
        select(ReviewAction)
        .join(Finding, Finding.id == ReviewAction.finding_id)
        .where(Finding.project_id == project_id)
    )
    if human_only:
        stmt = stmt.where(ReviewAction.reviewer_id.is_not(None))
    rows = db.execute(stmt.order_by(ReviewAction.created_at.desc(), ReviewAction.id.desc())).scalars().all()
    names = user_names(db)
    return {
        "items": [review_out(db, r, names) for r in rows[(page - 1) * page_size : page * page_size]],
        "total": len(rows),
        "page": page,
        "page_size": page_size,
    }
