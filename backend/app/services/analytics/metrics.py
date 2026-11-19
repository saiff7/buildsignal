"""Product metrics computed from the application database (no fabricated or mocked values)."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    Activity,
    AssessmentRun,
    DataQualitySnapshot,
    Delivery,
    EvaluationRun,
    Finding,
    Inspection,
    Material,
    ReviewAction,
    Rfi,
    SourceFile,
    SourceRecord,
    Submittal,
    TradePartner,
    UnresolvedReference,
    User,
)
from app.services.data_quality.dimensions import compute_dimensions
from app.services.readiness_engine.config_store import load_active_configs
from app.services.readiness_engine.context import build_context

REQUIREMENT_RULES = {
    "SUBMITTAL_REQUIRED_MISSING",
    "MATERIAL_REQUIRED_MISSING",
    "INSPECTION_REQUIRED_MISSING",
    "REQUIREMENT_PROFILE_MISSING",
}


def lookahead_window(weeks: int | None = None):
    s = get_settings()
    start = s.demo_reference_date
    return start, start + timedelta(days=7 * (weeks or s.lookahead_weeks) - 1)


def data_quality(db: Session, project_id: int) -> dict[str, Any]:
    from app.database import utcnow

    ctx = build_context(db, project_id, get_settings().demo_reference_date, load_active_configs(db), utcnow())
    return compute_dimensions(ctx)


def readiness_distribution(db: Session, project_id: int, lookahead_only: bool = False) -> dict[str, int]:
    q = select(Activity.readiness_status, func.count()).where(
        Activity.project_id == project_id, Activity.readiness_status.is_not(None)
    )
    if lookahead_only:
        start, end = lookahead_window()
        q = q.where(Activity.planned_start >= start, Activity.planned_start <= end)
    counts = dict(db.execute(q.group_by(Activity.readiness_status)).all())
    return {k: counts.get(k, 0) for k in ("BLOCKED", "NEEDS_REVIEW", "AT_RISK", "READY")}


def _avg_hours(deltas: list[float]) -> float | None:
    return round(sum(deltas) / len(deltas), 2) if deltas else None


def project_metrics(db: Session, project_id: int) -> dict[str, Any]:
    pid = project_id
    findings = db.execute(select(Finding).where(Finding.project_id == pid)).scalars().all()
    active = [f for f in findings if f.condition_active]
    open_wf = [f for f in active if f.status in ("OPEN", "ACKNOWLEDGED", "IN_PROGRESS", "REOPENED")]
    acts = {a.id: a for a in db.execute(select(Activity).where(Activity.project_id == pid)).scalars()}
    tps = {t.id: t for t in db.execute(select(TradePartner).where(TradePartner.project_id == pid)).scalars()}
    users = {u.id: u for u in db.execute(select(User)).scalars()}
    assessable = [a for a in acts.values() if a.readiness_status]
    start, end = lookahead_window()
    in_window = [a for a in assessable if a.planned_start and start <= a.planned_start <= end]

    by_category = Counter(f.category for f in active)
    by_party: Counter = Counter()
    by_owner: Counter = Counter()
    for f in active:
        a = acts.get(f.activity_id) if f.activity_id else None
        tp = tps.get(a.trade_partner_id) if a and a.trade_partner_id else None
        by_party[tp.company_name if tp else ("No trade partner" if a else "Project-level")] += 1
        by_owner[users[f.assigned_owner_id].display_name if f.assigned_owner_id in users else "Unassigned"] += 1

    # Review timing is based on human actions only (system actions are excluded).
    human = (
        db.execute(
            select(ReviewAction)
            .join(Finding, Finding.id == ReviewAction.finding_id)
            .where(Finding.project_id == pid, ReviewAction.reviewer_id.is_not(None))
            .order_by(ReviewAction.created_at)
        )
        .scalars()
        .all()
    )
    first_review: dict[int, Any] = {}
    resolution: dict[int, Any] = {}
    for ra in human:
        first_review.setdefault(ra.finding_id, ra.created_at)
        if ra.to_status == "RESOLVED":
            resolution[ra.finding_id] = ra.created_at
    fmap = {f.id: f for f in findings}
    to_review = [(t - fmap[i].detection_timestamp).total_seconds() / 3600 for i, t in first_review.items() if i in fmap]
    to_resolve = [(t - fmap[i].detection_timestamp).total_seconds() / 3600 for i, t in resolution.items() if i in fmap]

    source_records = db.execute(
        select(func.count()).select_from(SourceRecord).where(SourceRecord.project_id == pid)
    ).scalar()
    rejected = db.execute(
        select(func.coalesce(func.sum(SourceFile.records_rejected), 0)).where(
            SourceFile.project_id == pid, SourceFile.import_status == "COMMITTED"
        )
    ).scalar()
    duplicates = db.execute(
        select(func.count())
        .select_from(SourceRecord)
        .where(SourceRecord.project_id == pid, SourceRecord.apply_status == "UNCHANGED")
    ).scalar()
    no_prov = 0
    for model in (Activity, Rfi, Submittal, Material, Delivery, Inspection):
        no_prov += db.execute(
            select(func.count()).select_from(model).where(model.project_id == pid, model.source_record_id.is_(None))
        ).scalar()
    unresolved = db.execute(
        select(func.count()).select_from(UnresolvedReference).where(UnresolvedReference.project_id == pid)
    ).scalar()
    req_missing = {f.activity_id for f in active if f.rule_code in REQUIREMENT_RULES}
    latest_eval = db.execute(
        select(EvaluationRun)
        .where(EvaluationRun.evaluation_name == "rule_engine_scenarios", EvaluationRun.status == "COMPLETED")
        .order_by(EvaluationRun.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    with_ev = sum(1 for f in active if f.evidence)
    with_src = sum(1 for f in active if any(e.source_record_id for e in f.evidence))
    last_import = db.execute(
        select(SourceFile).where(SourceFile.project_id == pid).order_by(SourceFile.id.desc()).limit(1)
    ).scalar_one_or_none()
    dq = data_quality(db, pid)
    return {
        "reference_date": get_settings().demo_reference_date.isoformat(),
        "lookahead_window": {"start": start.isoformat(), "end": end.isoformat()},
        "activities_total": len(acts),
        "activities_assessed": len(assessable),
        "activities_in_lookahead": len(in_window),
        "lookahead_distribution": readiness_distribution(db, pid, lookahead_only=True),
        "readiness_distribution": readiness_distribution(db, pid),
        "activities_with_all_configured_record_links": sum(1 for a in assessable if a.id not in req_missing),
        "activities_with_unresolved_hard_prerequisites": sum(1 for a in assessable if a.readiness_status == "BLOCKED"),
        "activities_needing_data_review": sum(1 for a in assessable if a.readiness_status == "NEEDS_REVIEW"),
        "findings_active": len(active),
        "findings_open": len(open_wf),
        "findings_unassigned": sum(1 for f in open_wf if f.assigned_owner_id is None),
        "findings_critical_unresolved": sum(1 for f in open_wf if f.severity == "CRITICAL"),
        "findings_by_category": dict(sorted(by_category.items())),
        "findings_by_severity": dict(Counter(f.severity for f in active)),
        "findings_by_status": dict(Counter(f.status for f in findings)),
        "findings_by_responsible_party": dict(by_party.most_common()),
        "findings_by_assigned_owner": dict(by_owner.most_common()),
        "avg_hours_to_first_review": _avg_hours(to_review),
        "avg_hours_to_recorded_resolution": _avg_hours(to_resolve),
        "findings_reviewed": len(to_review),
        "findings_resolved_by_humans": len(to_resolve),
        "total_imported_records": source_records,
        "rejected_import_rows": rejected,
        "duplicate_records": duplicates,
        "unresolved_references": unresolved,
        "orphan_records": sum(1 for f in active if f.rule_code in ("ORPHANED_RECORD", "RFI_NO_LINKED_ACTIVITY")),
        "records_without_provenance": no_prov,
        "evidence_coverage": round(with_ev / len(active), 4) if active else None,
        "source_backed_evidence_coverage": round(with_src / len(active), 4) if active else None,
        "rule_evaluation_pass_rate": (
            round(latest_eval.passed_cases / latest_eval.total_cases, 4)
            if latest_eval and latest_eval.total_cases
            else None
        ),
        "rule_evaluation_run_id": latest_eval.id if latest_eval else None,
        "data_completeness_by_record_type": dq["completeness"]["by_record_type"],
        "data_quality_summary": {
            k: {"pct": v["pct"], "evaluated": v["evaluated"], "failing": v["failing"]} for k, v in dq.items()
        },
        "latest_import": None
        if last_import is None
        else {
            "id": last_import.id,
            "filename": last_import.original_filename,
            "record_type": last_import.record_type,
            "status": last_import.import_status,
            "imported_at": last_import.imported_at.isoformat(),
            "records_accepted": last_import.records_accepted,
            "records_rejected": last_import.records_rejected,
        },
    }


def findings_trend(db: Session, project_id: int) -> list[dict[str, Any]]:
    runs = db.execute(
        select(AssessmentRun).where(AssessmentRun.project_id == project_id).order_by(AssessmentRun.id)
    ).scalars()
    snaps: dict[int, dict[str, float | None]] = defaultdict(dict)
    for s in db.execute(select(DataQualitySnapshot).where(DataQualitySnapshot.project_id == project_id)).scalars():
        snaps[s.assessment_run_id][s.dimension] = round(100 * s.passing / s.evaluated, 1) if s.evaluated else None
    return [
        {
            "run_id": r.id,
            "trigger": r.trigger,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "blocked": r.blocked,
            "needs_review": r.needs_review,
            "at_risk": r.at_risk,
            "ready": r.ready,
            "findings_active": r.findings_active,
            "findings_created": r.findings_created,
            "findings_cleared": r.findings_cleared,
            "data_quality": snaps.get(r.id, {}),
            "rule_set_hash": r.rule_set_hash[:12],
        }
        for r in runs
    ]
