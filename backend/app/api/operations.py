"""Analytics, audit, ROI, evaluations, AI, system information and in-app documentation."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import evidence_out, get_or_404, project_or_404
from app.config import REPO_DIR, get_settings
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.core.hashing import sha256_hex
from app.core.permissions import REVIEW_AI, RUN_EVALUATION, USE_AI, actor_label, current_user, require
from app.database import get_db, utcnow
from app.models import (
    Activity,
    AiExtraction,
    AssessmentRun,
    AuditEvent,
    EvaluationRun,
    Finding,
    RequirementProfile,
    TradePartner,
    User,
)
from app.schemas.common import (
    EvaluationRequest,
    ExplainRequest,
    ExtractionReviewRequest,
    NoteExtractRequest,
    RoiRequest,
)
from app.services.ai.functions import explain_finding, extract_note
from app.services.ai.provider import get_provider
from app.services.analytics.metrics import findings_trend, project_metrics, readiness_distribution
from app.services.audit.chain import append_event, verify_chain
from app.services.evaluation.runner import run_and_persist
from app.services.reporting.exports import roi, to_csv

router = APIRouter(prefix="/api")


# ------------------------------------------------------------------------------------------- analytics


@router.get("/projects/{project_id}/metrics", tags=["analytics"], summary="Product and operational metrics")
def metrics(project_id: int, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    return project_metrics(db, project_id)


@router.get("/projects/{project_id}/readiness-distribution", tags=["analytics"])
def distribution(project_id: int, lookahead_only: bool = False, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    return readiness_distribution(db, project_id, lookahead_only)


@router.get(
    "/projects/{project_id}/findings-trend",
    tags=["analytics"],
    summary="Per-assessment-run classification, finding and data-quality trend",
)
def trend(project_id: int, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    return findings_trend(db, project_id)


@router.get("/projects/{project_id}/assessment-runs", tags=["analytics"])
def assessment_runs(project_id: int, db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=500)):
    project_or_404(db, project_id)
    runs = db.execute(
        select(AssessmentRun)
        .where(AssessmentRun.project_id == project_id)
        .order_by(AssessmentRun.id.desc())
        .limit(limit)
    ).scalars()
    return [
        {
            "id": r.id,
            "trigger": r.trigger,
            "actor": r.actor,
            "reference_date": r.reference_date.isoformat(),
            "rule_set_hash": r.rule_set_hash,
            "started_at": r.started_at.isoformat(),
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "activities_assessed": r.activities_assessed,
            "blocked": r.blocked,
            "needs_review": r.needs_review,
            "at_risk": r.at_risk,
            "ready": r.ready,
            "findings_active": r.findings_active,
            "findings_created": r.findings_created,
            "findings_cleared": r.findings_cleared,
            "findings_reopened": r.findings_reopened,
        }
        for r in runs
    ]


# ----------------------------------------------------------------------------------------------- audit


@router.get("/audit/events", tags=["audit"], summary="Hash-chained audit events (newest first)")
def audit_events(
    db: Session = Depends(get_db),
    action: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    stmt = select(AuditEvent)
    count = select(func.count()).select_from(AuditEvent)
    if action:
        stmt, count = stmt.where(AuditEvent.action == action), count.where(AuditEvent.action == action)
    rows = db.execute(
        stmt.order_by(AuditEvent.sequence_number.desc()).offset((page - 1) * page_size).limit(page_size)
    ).scalars()
    actions = sorted(db.execute(select(AuditEvent.action).distinct()).scalars())
    return {
        "items": [
            {
                "sequence_number": e.sequence_number,
                "actor": e.actor,
                "action": e.action,
                "entity_type": e.entity_type,
                "entity_id": e.entity_id,
                "payload": json.loads(e.event_payload),
                "previous_hash": e.previous_hash,
                "event_hash": e.event_hash,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ],
        "total": db.execute(count).scalar(),
        "page": page,
        "page_size": page_size,
        "actions": actions,
    }


@router.get("/audit/verify", tags=["audit"], summary="Recompute and verify the audit hash chain")
def audit_verify(db: Session = Depends(get_db)):
    return verify_chain(db).as_dict() | {"verified_at": utcnow().isoformat()}


# ------------------------------------------------------------------------------------------------- ROI


@router.post("/roi/calculate", tags=["roi"], summary="ROI scenario estimate (all assumptions supplied by the user)")
def roi_calculate(body: RoiRequest):
    return roi(body.model_dump())


@router.post("/roi/export.csv", tags=["roi"], response_class=PlainTextResponse, summary="ROI scenario summary as CSV")
def roi_export(body: RoiRequest):
    r = roi(body.model_dump())
    rows = [
        ["Label", r["label"]],
        *[[f"Input: {k}", v] for k, v in r["inputs"].items()],
        ["Weekly hours recovered", r["weekly_hours_recovered"]],
        ["Annual hours recovered", r["annual_hours_recovered"]],
        ["Estimated annual labor capacity value", r["annual_labor_capacity_value"]],
        ["Estimated net annual value", r["net_annual_value"]],
        ["Simple first-year net benefit", r["first_year_net_benefit"]],
        ["Break-even (weeks)", r["break_even_weeks"] if r["break_even_weeks"] is not None else r["break_even_note"]],
        *[["Caveat", c] for c in r["caveats"]],
    ]
    return PlainTextResponse(
        to_csv(["Item", "Value"], rows),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="buildsignal_roi_scenario.csv"'},
    )


# ----------------------------------------------------------------------------------------- evaluations


def _eval_out(r: EvaluationRun, full: bool = False) -> dict:
    out = {
        "id": r.id,
        "evaluation_name": r.evaluation_name,
        "status": r.status,
        "rule_version": r.rule_version,
        "dataset_version": r.dataset_version,
        "total_cases": r.total_cases,
        "passed_cases": r.passed_cases,
        "failed_cases": r.failed_cases,
        "false_clear_count": r.false_clear_count,
        "metrics": json.loads(r.metrics_json or "{}"),
        "triggered_by": r.triggered_by,
        "completed_at": r.completed_at.isoformat(),
    }
    if full:
        out["results"] = json.loads(r.results_json or "[]")
    return out


@router.post("/evaluations/run", tags=["evaluations"], summary="Run deterministic rule evaluations and persist results")
def evaluations_run(
    body: EvaluationRequest, db: Session = Depends(get_db), user: User = Depends(require(RUN_EVALUATION))
):
    runs = run_and_persist(db, body.suite, actor_label(user))
    return [_eval_out(r) for r in runs]


@router.get("/evaluations/history", tags=["evaluations"])
def evaluations_history(db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=500)):
    return [
        _eval_out(r) for r in db.execute(select(EvaluationRun).order_by(EvaluationRun.id.desc()).limit(limit)).scalars()
    ]


@router.get("/evaluations/{evaluation_id}", tags=["evaluations"])
def evaluation_detail(evaluation_id: int, db: Session = Depends(get_db)):
    return _eval_out(get_or_404(db, EvaluationRun, evaluation_id, "Evaluation"), full=True)


# -------------------------------------------------------------------------------------------------- AI


def _known(db: Session, project_id: int) -> tuple[set[str], set[str]]:
    codes = {
        c.upper() for c in db.execute(select(Activity.activity_code).where(Activity.project_id == project_id)).scalars()
    }
    trades = {
        t
        for t in db.execute(
            select(RequirementProfile.trade_type).where(RequirementProfile.project_id == project_id)
        ).scalars()
    }
    trades |= {
        t
        for t in db.execute(select(TradePartner.trade_type).where(TradePartner.project_id == project_id)).scalars()
        if t
    }
    return codes, trades


@router.get("/ai/status", tags=["ai"], summary="Local model availability (core features never depend on it)")
def ai_status():
    s = get_settings()
    if not s.ai_enabled:
        return {"available": False, "enabled": False, "detail": "AI features are disabled by configuration."}
    return get_provider().status() | {"enabled": True, "local_only": True}


@router.post("/ai/extract-note", tags=["ai"], summary="Function A: unverified extraction from a field note")
def ai_extract(body: NoteExtractRequest, db: Session = Depends(get_db), user: User = Depends(require(USE_AI))):
    project_or_404(db, body.project_id)
    if not get_settings().ai_enabled:
        raise ValidationFailedError("AI features are disabled by configuration.", code="ai_disabled")
    provider = get_provider()
    codes, trades = _known(db, body.project_id)
    result = extract_note(provider, body.note, codes, trades)
    rec = AiExtraction(
        project_id=body.project_id,
        note_text=body.note,
        note_sha256=sha256_hex(body.note),
        model=provider.model,
        result_json=json.dumps(result.get("extraction")),
        validation_json=json.dumps({k: v for k, v in result.items() if k != "extraction"}),
        status=result["status"],
    )
    db.add(rec)
    db.flush()
    append_event(
        db,
        actor=actor_label(user),
        action="AI_EXTRACTION_CREATED",
        entity_type="ai_extraction",
        entity_id=rec.id,
        payload={
            "project_id": body.project_id,
            "model": provider.model,
            "note_sha256": rec.note_sha256,
            "status": rec.status,
        },
    )
    db.commit()
    return {"id": rec.id, **result}


@router.get("/projects/{project_id}/ai/extractions", tags=["ai"])
def ai_extractions(project_id: int, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    names = {u.id: u.display_name for u in db.execute(select(User)).scalars()}
    return [
        {
            "id": x.id,
            "note_text": x.note_text,
            "model": x.model,
            "status": x.status,
            "extraction": json.loads(x.result_json or "null"),
            "validation": json.loads(x.validation_json or "{}"),
            "reviewer": names.get(x.reviewer_id),
            "review_comment": x.review_comment,
            "created_at": x.created_at.isoformat(),
            "reviewed_at": x.reviewed_at.isoformat() if x.reviewed_at else None,
        }
        for x in db.execute(
            select(AiExtraction).where(AiExtraction.project_id == project_id).order_by(AiExtraction.id.desc())
        ).scalars()
    ]


@router.post("/ai/extractions/{extraction_id}/review", tags=["ai"], summary="Human accepts or rejects an AI extraction")
def ai_review(
    extraction_id: int,
    body: ExtractionReviewRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require(REVIEW_AI)),
):
    x = get_or_404(db, AiExtraction, extraction_id, "Extraction")
    if x.status in ("ACCEPTED", "REJECTED"):
        raise ValidationFailedError("This extraction has already been reviewed.", code="already_reviewed")
    x.status, x.reviewer_id, x.review_comment, x.reviewed_at = body.decision, user.id, body.comment, utcnow()
    append_event(
        db,
        actor=actor_label(user),
        action="AI_EXTRACTION_REVIEWED",
        entity_type="ai_extraction",
        entity_id=x.id,
        payload={"decision": body.decision},
    )
    db.commit()
    return {
        "id": x.id,
        "status": x.status,
        "note": "Accepted extractions are reference information only; they do not create findings or change "
        "classifications.",
    }


@router.post("/ai/explain-finding", tags=["ai"], summary="Function B: plain-language explanation of a finding")
def ai_explain(body: ExplainRequest, db: Session = Depends(get_db), user: User | None = Depends(current_user)):
    f = get_or_404(db, Finding, body.finding_id, "Finding")
    evidence = [evidence_out(db, e).model_dump(mode="json") for e in f.evidence]
    finding = {
        "rule_code": f.rule_code,
        "rule_version": f.rule_version,
        "title": f.title,
        "description": f.description,
        "severity": f.severity,
        "classification_effect": f.classification_effect,
        "category": f.category,
    }
    provider = None
    if get_settings().ai_enabled:
        p = get_provider()
        if p.status().get("available"):
            provider = p
    result = explain_finding(provider, finding, evidence)
    append_event(
        db,
        actor=actor_label(user),
        action="AI_EXPLANATION_GENERATED",
        entity_type="finding",
        entity_id=f.id,
        payload={
            "mode": result["mode"],
            "model": result.get("model"),
            "guardrail_problems": len(result.get("guardrail_problems", [])),
        },
    )
    db.commit()
    return result | {
        "finding_id": f.id,
        "source_evidence": evidence,
        "label": "AI-generated summary. Source evidence below is shown verbatim and is authoritative."
        if result["mode"] == "AI"
        else "Template explanation generated from the deterministic finding.",
    }


# ------------------------------------------------------------------------------------- system and docs


@router.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok"}


@router.get("/system/info", tags=["system"], summary="Runtime configuration relevant to users")
def system_info(db: Session = Depends(get_db)):
    s = get_settings()
    head = db.execute(select(AuditEvent).order_by(AuditEvent.sequence_number.desc()).limit(1)).scalar_one_or_none()
    return {
        "app": s.app_name,
        "version": "0.1.0",
        "environment": s.environment,
        "reference_date": s.demo_reference_date.isoformat(),
        "lookahead_weeks": s.lookahead_weeks,
        "database": s.database_url.split(":", 1)[0],
        "max_upload_mb": s.max_upload_mb,
        "ai_enabled": s.ai_enabled,
        "ai_model": s.ollama_model,
        "audit_events": head.sequence_number if head else 0,
        "synthetic_data_notice": "Demo data is synthetic and fictional. Do not upload real project information "
        "without organizational approval.",
        "identity_notice": "Demo users are simulated identities selected in the UI; there is no authentication.",
    }


DOCS_DIR = REPO_DIR / "docs"


@router.get("/documentation", tags=["system"], summary="List documentation pages")
def docs_index():
    files = sorted(DOCS_DIR.glob("*.md")) if DOCS_DIR.exists() else []
    readme = REPO_DIR / "README.md"
    items = ([{"slug": "README", "title": "README"}] if readme.exists() else []) + [
        {"slug": p.stem, "title": p.stem.replace("_", " ").title()} for p in files
    ]
    return items


@router.get("/documentation/{slug}", tags=["system"], response_class=PlainTextResponse)
def docs_page(slug: str):
    if not slug.replace("_", "").isalnum():
        raise NotFoundError("Document not found.")
    path: Path = (REPO_DIR / "README.md") if slug == "README" else (DOCS_DIR / f"{slug}.md")
    if not path.resolve().is_relative_to(REPO_DIR.resolve()) or not path.exists():
        raise NotFoundError("Document not found.")
    return PlainTextResponse(path.read_text(encoding="utf-8"), media_type="text/markdown")
