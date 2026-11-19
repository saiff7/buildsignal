"""Readiness engine: run the rules, classify activities, persist findings and history.

Classification precedence (documented in docs/readiness_rules.md):
    BLOCKED > NEEDS_REVIEW > AT_RISK > READY
An activity is READY only when every configured requirement is documented and no BLOCKING, REVIEW or
WARNING finding is active. Missing records are findings, never silently ignored.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.hashing import sha256_hex
from app.database import utcnow
from app.models import (
    Activity,
    ActivityAssessment,
    AssessmentRun,
    DataQualitySnapshot,
    Finding,
    FindingEvidence,
    ReviewAction,
)
from app.services.audit.chain import append_event
from app.services.data_quality.dimensions import compute_dimensions
from app.services.evidence.builder import config_evidence, field_evidence
from app.services.readiness_engine.catalog import (
    PRECEDENCE_TEXT,
    RULES,
    Detection,
    classify_from_effects,
)
from app.services.readiness_engine.config_store import load_active_configs, rule_set_fingerprint
from app.services.readiness_engine.context import EngineContext, RuleConfig, build_context
from app.services.readiness_engine.rules import predecessor_blocked, profile_for

ACTIVE_WORKFLOW = ("OPEN", "ACKNOWLEDGED", "IN_PROGRESS", "REOPENED")


def fingerprint(project_id: int, det: Detection) -> str:
    return sha256_hex(f"{project_id}|{det.rule_code}|{det.activity_id or 'PROJECT'}|{det.subject_key}")


@dataclass
class EvaluationOutput:
    detections: list[Detection]
    classifications: dict[int, str]


def _classify(ctx: EngineContext, detections: list[Detection]) -> dict[int, str]:
    effects: dict[int, list[str]] = defaultdict(list)
    for d in detections:
        if d.activity_id is not None:
            effects[d.activity_id].append(ctx.configs[d.rule_code].effect)
    return {aid: classify_from_effects(effects.get(aid, [])) for aid in ctx.assessable_ids()}


def evaluate(ctx: EngineContext) -> EvaluationOutput:
    """Pure evaluation (no persistence). Deterministic for a given snapshot and configuration."""
    detections: list[Detection] = []
    seen: set[tuple] = set()

    def add(items: list[Detection]) -> None:
        for d in items:
            key = (d.rule_code, d.activity_id, d.subject_key)
            if key not in seen:
                seen.add(key)
                detections.append(d)

    for code in sorted(RULES):
        rd = RULES[code]
        cfg = ctx.configs.get(code)
        if rd.phase != "primary" or rd.func is None or cfg is None or not cfg.enabled:
            continue
        add(rd.func(ctx, cfg))
    classes = _classify(ctx, detections)
    cfg = ctx.configs.get("PREDECESSOR_BLOCKED")
    if cfg and cfg.enabled:
        add(predecessor_blocked(ctx, cfg, classes))
        classes = _classify(ctx, detections)
    return EvaluationOutput(detections, classes)


def _owner_unassigned(db: Session, ctx: EngineContext, cfg: RuleConfig, current_fps: set[str]) -> list[Detection]:
    threshold = timedelta(hours=float(cfg.params.get("threshold_hours", 48)))
    rows = (
        db.execute(
            select(Finding).where(
                Finding.project_id == ctx.project.id,
                Finding.activity_id.is_not(None),
                Finding.status.in_(("OPEN", "REOPENED")),
                Finding.assigned_owner_id.is_(None),
                Finding.classification_effect.in_(("BLOCKING", "REVIEW")),
                Finding.severity.in_(("CRITICAL", "HIGH")),
            )
        )
        .scalars()
        .all()
    )
    by_act: dict[int, list[Finding]] = defaultdict(list)
    for f in rows:
        if f.fingerprint in current_fps and ctx.now - f.detection_timestamp >= threshold:
            by_act[f.activity_id].append(f)
    out = []
    for aid, fs in sorted(by_act.items()):
        a = ctx.activities.get(aid)
        if not a or not ctx.is_assessable(a):
            continue
        codes = ", ".join(sorted({f.rule_code for f in fs}))
        out.append(
            Detection(
                cfg.code,
                aid,
                "unassigned",
                f"{len(fs)} critical finding(s) on {a.activity_code} have no action owner",
                f"Findings {codes} have been open for more than {cfg.params.get('threshold_hours')} hours "
                "without an assigned action owner.",
                field_evidence(ctx, a, ["activity_code"])
                + [
                    config_evidence(
                        f"FINDING_OWNER_UNASSIGNED v{cfg.version}: threshold_hours = "
                        f"{cfg.params.get('threshold_hours')}"
                    )
                ],
                [f"finding:{f.id}" for f in fs],
            )
        )
    return out


def _evidence_rows(det: Detection) -> list[FindingEvidence]:
    return [
        FindingEvidence(
            source_record_id=e.source_record_id,
            evidence_type=e.evidence_type,
            evidence_reference=e.reference,
            field_name=e.field_name,
            quoted_value=e.quoted_value,
            source_hash=e.source_hash,
        )
        for e in det.evidence
    ]


def _evidence_sig(items) -> list[tuple]:
    return sorted((e.evidence_type, e.source_record_id or 0, e.field_name or "", e.quoted_value or "") for e in items)


def run_assessment(
    db: Session,
    project_id: int,
    *,
    trigger: str,
    actor: str = "system",
    reference_date: date | None = None,
    now: datetime | None = None,
) -> AssessmentRun:
    ref = reference_date or get_settings().demo_reference_date
    now = now or utcnow()
    configs = load_active_configs(db)
    rs_hash, versions = rule_set_fingerprint(configs)
    ctx = build_context(db, project_id, ref, configs, now)
    result = evaluate(ctx)
    detections = list(result.detections)
    fps = {fingerprint(project_id, d) for d in detections}
    wf_cfg = configs.get("FINDING_OWNER_UNASSIGNED")
    if wf_cfg and wf_cfg.enabled:
        detections += _owner_unassigned(db, ctx, wf_cfg, fps)

    run = AssessmentRun(
        project_id=project_id,
        trigger=trigger,
        actor=actor,
        reference_date=ref,
        rule_set_hash=rs_hash,
        rule_versions_json=json.dumps(versions, sort_keys=True),
        started_at=now,
    )
    db.add(run)
    db.flush()

    existing = {f.fingerprint: f for f in db.execute(select(Finding).where(Finding.project_id == project_id)).scalars()}
    seen: dict[str, Finding] = {}
    created = reopened = cleared = 0
    changes: list[dict] = []
    for det in detections:
        fp = fingerprint(project_id, det)
        if fp in seen:
            continue
        cfg = configs[det.rule_code]
        rd = RULES[det.rule_code]
        f = existing.get(fp)
        if f is None:
            f = Finding(
                project_id=project_id,
                activity_id=det.activity_id,
                rule_code=det.rule_code,
                category=rd.category,
                severity=cfg.severity,
                classification_effect=cfg.effect,
                title=det.title[:300],
                description=det.description,
                status="OPEN",
                detection_timestamp=now,
                last_detected_at=now,
                rule_version=cfg.version,
                confidence=det.confidence,
                condition_active=True,
                fingerprint=fp,
                subject_key=det.subject_key[:200],
                input_record_ids_json=json.dumps(det.input_record_ids),
            )
            f.evidence = _evidence_rows(det)
            db.add(f)
            created += 1
        else:
            was_active = f.condition_active
            f.title, f.description = det.title[:300], det.description
            f.severity, f.classification_effect, f.rule_version = cfg.severity, cfg.effect, cfg.version
            f.confidence = det.confidence
            f.input_record_ids_json = json.dumps(det.input_record_ids)
            f.last_detected_at = now
            f.condition_active = True
            if _evidence_sig(f.evidence) != _evidence_sig(det.evidence):
                f.evidence = _evidence_rows(det)
            reopen = f.status == "RESOLVED" or (f.status == "DISMISSED" and not was_active)
            if reopen:
                prev = f.status
                f.status = "REOPENED"
                f.resolution_timestamp = None
                db.add(
                    ReviewAction(
                        finding_id=f.id,
                        action_type="SYSTEM_REOPEN",
                        actor="system",
                        from_status=prev,
                        to_status="REOPENED",
                        comment=f"Condition still present in source data (assessment run {run.id}).",
                    )
                )
                reopened += 1
                changes.append({"finding_id": f.id, "from": prev, "to": "REOPENED"})
        seen[fp] = f
    for fp, f in existing.items():
        if fp in seen or not f.condition_active:
            continue
        f.condition_active = False
        if f.status in ACTIVE_WORKFLOW:
            prev = f.status
            f.status = "RESOLVED"
            f.resolution_timestamp = now
            db.add(
                ReviewAction(
                    finding_id=f.id,
                    action_type="SYSTEM_CONDITION_CLEARED",
                    actor="system",
                    from_status=prev,
                    to_status="RESOLVED",
                    comment=f"Condition no longer detected in source data (assessment run {run.id}).",
                )
            )
            cleared += 1
            changes.append({"finding_id": f.id, "from": prev, "to": "RESOLVED"})
    db.flush()

    # Classification (the engine's, not the human workflow) and preserved history.
    by_act: dict[int, list[Finding]] = defaultdict(list)
    for f in seen.values():
        if f.activity_id is not None:
            by_act[f.activity_id].append(f)
    counts = {"BLOCKED": 0, "NEEDS_REVIEW": 0, "AT_RISK": 0, "READY": 0}
    for aid, act in ctx.activities.items():
        if not ctx.is_assessable(act):
            act.readiness_status = None
            act.readiness_assessed_at = now
            continue
        fs = sorted(by_act.get(aid, []), key=lambda x: (x.rule_code, x.id))
        cls = classify_from_effects([f.classification_effect for f in fs])
        counts[cls] += 1
        act.readiness_status = cls
        act.readiness_assessed_at = now
        p = profile_for(ctx, act)
        effect_counts: dict[str, int] = defaultdict(int)
        for f in fs:
            effect_counts[f.classification_effect] += 1
        summary = (
            cls
            if not fs
            else cls
            + ": "
            + ", ".join(f"{n} {e.lower()}" for e, n in sorted(effect_counts.items(), key=lambda kv: kv[0]))
        )
        reasoning = {
            "classification": cls,
            "precedence": PRECEDENCE_TEXT,
            "rule_set_hash": rs_hash,
            "reference_date": ref.isoformat(),
            "summary": summary,
            "requirement_profile": None
            if p is None
            else {
                "trade_type": p.trade_type,
                "version": p.version,
                "requires_submittal": p.requires_submittal,
                "requires_material": p.requires_material,
                "requires_inspection": p.requires_inspection,
                "requires_owner": p.requires_owner,
                "requires_trade_partner": p.requires_trade_partner,
                "requires_work_area": p.requires_work_area,
            },
            "linked_records": {k: len(ctx.linked(k, aid)) for k in ("rfi", "submittal", "material", "inspection")},
            "findings": [
                {
                    "finding_id": f.id,
                    "rule_code": f.rule_code,
                    "rule_version": f.rule_version,
                    "effect": f.classification_effect,
                    "severity": f.severity,
                    "title": f.title,
                }
                for f in fs
            ],
        }
        db.add(
            ActivityAssessment(
                assessment_run_id=run.id,
                activity_id=aid,
                classification=cls,
                reasoning_json=json.dumps(reasoning, sort_keys=True),
                finding_ids_json=json.dumps([f.id for f in fs]),
                assessed_at=now,
            )
        )
    dq = compute_dimensions(ctx)
    for dim, r in dq.items():
        db.add(
            DataQualitySnapshot(
                project_id=project_id,
                assessment_run_id=run.id,
                reference_date=ref,
                dimension=dim,
                evaluated=r["evaluated"],
                passing=r["passing"],
                created_at=now,
            )
        )
    run.activities_assessed = sum(counts.values())
    run.blocked, run.needs_review = counts["BLOCKED"], counts["NEEDS_REVIEW"]
    run.at_risk, run.ready = counts["AT_RISK"], counts["READY"]
    run.findings_active = len(seen)
    run.findings_created, run.findings_cleared, run.findings_reopened = created, cleared, reopened
    run.completed_at = utcnow()
    append_event(
        db,
        actor=actor,
        action="ASSESSMENT_RUN",
        entity_type="assessment_run",
        entity_id=run.id,
        payload={
            "project_id": project_id,
            "trigger": trigger,
            "reference_date": ref.isoformat(),
            "rule_set_hash": rs_hash,
            "classifications": counts,
            "findings_active": len(seen),
            "findings_created": created,
            "findings_cleared": cleared,
            "findings_reopened": reopened,
            "system_status_changes": changes[:200],
        },
    )
    db.flush()
    return run


def latest_assessment(db: Session, activity_id: int) -> ActivityAssessment | None:
    return db.execute(
        select(ActivityAssessment)
        .where(ActivityAssessment.activity_id == activity_id)
        .order_by(ActivityAssessment.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def assessable_activity_ids(db: Session, project_id: int) -> list[int]:
    return list(
        db.execute(
            select(Activity.id).where(Activity.project_id == project_id, Activity.status != "COMPLETE")
        ).scalars()
    )
