"""Reproducible evaluation of the deterministic rule engine.

For every case: load the input dataset into an isolated in-memory database through the real ingestion
pipeline (parse -> validate -> normalise -> resolve), run the readiness engine, and compare findings and
classifications with hand-written expectations. AI evaluation is reported separately (see ai_eval.py).

Metrics
  * Finding-level precision / recall / F1 over (case, activity|PROJECT, rule_code) tuples.
  * Per-rule precision / recall.
  * Activity classification accuracy.
  * False-clear count: an activity classified READY although its expected classification is BLOCKED or
    NEEDS_REVIEW (a hard-blocking or required-review condition).
  * False-positive count: findings that were not expected.
  * Evidence coverage: share of generated findings with at least one evidence item, and with at least one
    item backed by a source record.
  * Referential-integrity detection recall over integrity rule codes.
  * Reproducibility: re-running the engine on the same snapshot yields identical findings and classes.
"""

from __future__ import annotations

import json
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import BACKEND_DIR
from app.core.hashing import canonical_json, sha256_hex
from app.database import Base, make_engine
from app.models import Activity, EvaluationRun, Finding, Project, RequirementProfile, User, WorkArea
from app.services.audit.chain import append_event
from app.services.evaluation import scenarios as sc
from app.services.ingestion.pipeline import commit_content
from app.services.readiness_engine.config_store import (
    ensure_rule_versions,
    load_active_configs,
    rule_set_fingerprint,
    update_rule_config,
)
from app.services.readiness_engine.context import build_context
from app.services.readiness_engine.engine import evaluate, run_assessment

IMPORT_ORDER = [
    "trade_partners",
    "activities",
    "dependencies",
    "rfis",
    "submittals",
    "materials",
    "deliveries",
    "inspections",
]
INTEGRITY_RULES = {
    "REFERENCE_UNRESOLVED",
    "AMBIGUOUS_REFERENCE",
    "ORPHANED_RECORD",
    "DEPENDENCY_MISSING_ACTIVITY",
    "RFI_NO_LINKED_ACTIVITY",
    "DUPLICATE_EXTERNAL_ID",
    "MISSING_PROVENANCE",
    "REVISION_CONFLICT",
    "RFI_STATUS_CONFLICT",
}
NOW = datetime(2026, 11, 16, 12, 0, 0)
EVAL_PROFILES = {
    "MECHANICAL": (True, True, False, True),
    "PLUMBING": (True, True, True, True),
    "GENERAL_CONDITIONS": (False, False, False, False),
    "CONCRETE": (True, False, True, True),
}


def _isolated_session() -> Session:
    eng = make_engine("sqlite://")
    eng.pool = StaticPool(eng.pool._creator)  # single shared in-memory connection
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)()


def _json_bytes(rows: list[dict]) -> bytes:
    return json.dumps({"records": rows}).encode()


def _setup_project(db: Session, code: str) -> Project:
    p = Project(project_code=code, name=f"Evaluation {code}", status="ACTIVE")
    db.add(p)
    db.flush()
    for area in ("WA-1", "WA-2"):
        db.add(WorkArea(project_id=p.id, area_code=area, name=area))
    for trade, (sub, mat, ins, tp) in EVAL_PROFILES.items():
        db.add(
            RequirementProfile(
                project_id=p.id,
                trade_type=trade,
                requires_submittal=sub,
                requires_material=mat,
                requires_inspection=ins,
                requires_trade_partner=tp,
            )
        )
    db.add(User(display_name="Eval Engineer", email="pe@example.com", role="PROJECT_ENGINEER", active=True))
    ensure_rule_versions(db)
    db.commit()
    return p


def _actual(db: Session, project_id: int) -> tuple[dict[str, dict], list[str]]:
    acts = {a.id: a for a in db.execute(select(Activity).where(Activity.project_id == project_id)).scalars()}
    per: dict[str, dict] = {
        a.activity_code: {"classification": a.readiness_status, "findings": set()} for a in acts.values()
    }
    project: set[str] = set()
    for f in db.execute(
        select(Finding).where(Finding.project_id == project_id, Finding.condition_active.is_(True))
    ).scalars():
        if f.activity_id is None:
            project.add(f.rule_code)
        else:
            per[acts[f.activity_id].activity_code]["findings"].add(f.rule_code)
    return {
        k: {"classification": v["classification"], "findings": sorted(v["findings"])} for k, v in per.items()
    }, sorted(project)


def _evidence_stats(db: Session, project_id: int) -> dict[str, int]:
    fs = (
        db.execute(select(Finding).where(Finding.project_id == project_id, Finding.condition_active.is_(True)))
        .scalars()
        .all()
    )
    return {
        "findings": len(fs),
        "with_evidence": sum(1 for f in fs if f.evidence),
        "with_source_evidence": sum(1 for f in fs if any(e.source_record_id for e in f.evidence)),
        "missing_provenance_findings": sum(1 for f in fs if f.rule_code == "MISSING_PROVENANCE"),
    }


def _reproducible(db: Session, project_id: int, reference_date) -> bool:
    configs = load_active_configs(db)
    a = evaluate(build_context(db, project_id, reference_date, configs, NOW))
    b = evaluate(build_context(db, project_id, reference_date, configs, NOW))

    def key(out):
        return (
            sorted((d.rule_code, d.activity_id or 0, d.subject_key) for d in out.detections),
            sorted(out.classifications.items()),
        )

    return key(a) == key(b)


def run_scenario(scenario: dict) -> dict[str, Any]:
    db = _isolated_session()
    try:
        project = _setup_project(db, scenario["id"])
        for code, change in scenario["rule_overrides"].items():
            update_rule_config(db, code, change, actor="evaluation", reason=f"Scenario {scenario['id']} override")
        db.commit()
        ds = sc.build_dataset(scenario)
        for rt in IMPORT_ORDER:
            if ds.get(rt):
                commit_content(
                    db,
                    project,
                    rt,
                    _json_bytes(ds[rt]),
                    f"{rt}.json",
                    actor="evaluation",
                    recalculate=False,
                    store_file=False,
                    reference_date=sc.R,
                )
        for rt, system, rows in scenario["extra_files"]:
            rows = rows if isinstance(rows, list) else sc.named_extra(rows, ds)
            commit_content(
                db,
                project,
                rt,
                _json_bytes(rows),
                f"{rt}_{system.lower()}.json",
                actor="evaluation",
                source_system=system,
                recalculate=False,
                store_file=False,
                reference_date=sc.R,
            )
        if scenario.get("post_load") == "strip_activity_provenance":
            for a in db.execute(select(Activity).where(Activity.project_id == project.id)).scalars():
                a.source_record_id = None
            db.commit()
        run_assessment(db, project.id, trigger="EVALUATION", actor="evaluation", reference_date=sc.R, now=NOW)
        db.commit()
        actual, project_actual = _actual(db, project.id)
        result = compare(scenario["expected"], scenario["project_findings"], actual, project_actual)
        result.update(
            {
                "id": scenario["id"],
                "name": scenario["name"],
                "category": scenario["category"],
                "critical": scenario["critical"],
                "evidence": _evidence_stats(db, project.id),
                "reproducible": _reproducible(db, project.id, sc.R),
                "error": None,
            }
        )
        return result
    except Exception as exc:  # noqa: BLE001 - an evaluation failure must be reported, not hidden
        return {
            "id": scenario["id"],
            "name": scenario["name"],
            "category": scenario["category"],
            "critical": scenario["critical"],
            "passed": False,
            "error": f"{type(exc).__name__}: {exc}",
            "expected_tuples": [],
            "actual_tuples": [],
            "classification_results": [],
            "evidence": {},
            "reproducible": False,
        }
    finally:
        db.close()


def compare(
    expected: dict[str, dict], expected_project: list[str], actual: dict[str, dict], actual_project: list[str]
) -> dict[str, Any]:
    exp_t = {(code, rule) for code, e in expected.items() for rule in e["findings"]} | {
        ("PROJECT", r) for r in expected_project
    }
    act_t = {(code, rule) for code, a in actual.items() for rule in a["findings"]} | {
        ("PROJECT", r) for r in actual_project
    }
    cls = []
    for code in sorted(set(expected) | set(actual)):
        e = expected.get(code, {}).get("classification", "UNSPECIFIED")
        a = actual.get(code, {}).get("classification")
        false_clear = a == "READY" and e in ("BLOCKED", "NEEDS_REVIEW")
        cls.append({"activity": code, "expected": e, "actual": a, "correct": e == a, "false_clear": false_clear})
    passed = exp_t == act_t and all(c["correct"] for c in cls)
    return {
        "passed": passed,
        "expected_tuples": sorted(exp_t),
        "actual_tuples": sorted(act_t),
        "missing": sorted(exp_t - act_t),
        "unexpected": sorted(act_t - exp_t),
        "classification_results": cls,
    }


def summarise(results: list[dict]) -> dict[str, Any]:
    tp = fp = fn = 0
    per_rule: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    for r in results:
        e = {(x[0], x[1]) for x in r["expected_tuples"]}
        a = {(x[0], x[1]) for x in r["actual_tuples"]}
        for t in e & a:
            per_rule[t[1]]["tp"] += 1
        for t in a - e:
            per_rule[t[1]]["fp"] += 1
        for t in e - a:
            per_rule[t[1]]["fn"] += 1
        tp, fp, fn = tp + len(e & a), fp + len(a - e), fn + len(e - a)

    def prf(t: int, f_p: int, f_n: int) -> dict[str, float | None]:
        p = t / (t + f_p) if t + f_p else None
        rc = t / (t + f_n) if t + f_n else None
        f1 = 2 * p * rc / (p + rc) if p and rc else (0.0 if p is not None and rc is not None else None)
        return {"precision": p, "recall": rc, "f1": f1}

    cls = [c for r in results for c in r["classification_results"]]
    integ_tp = sum(v["tp"] for k, v in per_rule.items() if k in INTEGRITY_RULES)
    integ_fn = sum(v["fn"] for k, v in per_rule.items() if k in INTEGRITY_RULES)
    ev = [r["evidence"] for r in results if r.get("evidence")]
    total_f = sum(e["findings"] for e in ev)
    critical = [r for r in results if r["critical"]]
    return {
        "cases": len(results),
        "passed": sum(r["passed"] for r in results),
        "failed": sum(not r["passed"] for r in results),
        "errors": sum(1 for r in results if r.get("error")),
        "finding_level": {**prf(tp, fp, fn), "tp": tp, "fp": fp, "fn": fn},
        "per_rule": {k: {**v, **prf(v["tp"], v["fp"], v["fn"])} for k, v in sorted(per_rule.items())},
        "classification_accuracy": (sum(c["correct"] for c in cls) / len(cls)) if cls else None,
        "classifications_evaluated": len(cls),
        "false_clear_count": sum(c["false_clear"] for c in cls),
        "false_positive_count": fp,
        "false_negative_count": fn,
        "evidence_coverage": (sum(e["with_evidence"] for e in ev) / total_f) if total_f else None,
        "source_backed_evidence_coverage": (sum(e["with_source_evidence"] for e in ev) / total_f) if total_f else None,
        "findings_generated": total_f,
        "missing_provenance_findings": sum(e["missing_provenance_findings"] for e in ev),
        "referential_integrity_detection_recall": (integ_tp / (integ_tp + integ_fn)) if integ_tp + integ_fn else None,
        "critical_cases": len(critical),
        "critical_passed": sum(r["passed"] for r in critical),
        "reproducible_cases": sum(1 for r in results if r.get("reproducible")),
        "targets": {"critical_handling": "100%", "false_clear": 0, "evidence_coverage": "100%"},
    }


def run_rule_scenarios() -> dict[str, Any]:
    results = [run_scenario(s) for s in sc.SCENARIOS]
    return {"results": results, "metrics": summarise(results)}


def run_seed_ground_truth() -> dict[str, Any]:
    from app.seed.seed import run_seed

    gt = json.loads((BACKEND_DIR / "seed_data" / "ground_truth.json").read_text())
    db = _isolated_session()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            run_seed(db, reference_date=sc.R, files_dir=Path(tmp), store_files=False)
        project = db.execute(select(Project).where(Project.project_code == "HPT-001")).scalar_one()
        actual, project_actual = _actual(db, project.id)
        expected = {
            k: {"classification": v["classification"], "findings": sorted(v["findings"])}
            for k, v in gt["activities"].items()
        }
        result = compare(expected, gt["project_level_findings"], actual, project_actual)
        critical = any(v.get("critical") for v in gt["activities"].values())
        result.update(
            {
                "id": "SEED-HPT-001",
                "name": "Harbor Point seed dataset vs ground_truth.json",
                "category": "seed",
                "critical": critical,
                "evidence": _evidence_stats(db, project.id),
                "reproducible": _reproducible(db, project.id, sc.R),
                "error": None,
            }
        )
        return {"results": [result], "metrics": summarise([result]), "dataset_version": gt["dataset_version"]}
    finally:
        db.close()


def persist(db: Session, name: str, payload: dict[str, Any], dataset_version: str, actor: str) -> EvaluationRun:
    configs = load_active_configs(db)
    rs_hash, _ = rule_set_fingerprint(configs)
    m = payload["metrics"]
    run = EvaluationRun(
        evaluation_name=name,
        status="COMPLETED",
        rule_version=rs_hash[:16],
        dataset_version=dataset_version,
        total_cases=m["cases"],
        passed_cases=m["passed"],
        failed_cases=m["failed"],
        false_clear_count=m["false_clear_count"],
        metrics_json=canonical_json(m),
        results_json=canonical_json(payload["results"]),
        triggered_by=actor,
    )
    db.add(run)
    db.flush()
    append_event(
        db,
        actor=actor,
        action="EVALUATION_RUN",
        entity_type="evaluation_run",
        entity_id=run.id,
        payload={
            "name": name,
            "dataset_version": dataset_version,
            "cases": m["cases"],
            "passed": m["passed"],
            "false_clear_count": m["false_clear_count"],
            "results_sha256": sha256_hex(canonical_json(payload["results"])),
        },
    )
    db.commit()
    return run


def run_and_persist(db: Session, suite: str, actor: str) -> list[EvaluationRun]:
    runs = []
    if suite in ("rules", "all"):
        runs.append(persist(db, "rule_engine_scenarios", run_rule_scenarios(), sc.DATASET_VERSION, actor))
    if suite in ("seed", "all"):
        payload = run_seed_ground_truth()
        runs.append(persist(db, "seed_ground_truth", payload, payload["dataset_version"], actor))
    return runs
