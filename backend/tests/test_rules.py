"""Rule engine: every golden scenario, rule coverage, precedence, historical versions and workflow rules."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import Activity, ActivityAssessment, Finding
from app.services.evaluation import scenarios as sc
from app.services.evaluation.runner import run_scenario
from app.services.ingestion import pipeline
from app.services.readiness_engine.catalog import RULES, classify_from_effects
from app.services.readiness_engine.config_store import update_rule_config
from app.services.readiness_engine.engine import run_assessment


@pytest.mark.parametrize("scenario", sc.SCENARIOS, ids=[s["id"] for s in sc.SCENARIOS])
def test_golden_scenario(scenario):
    r = run_scenario(scenario)
    assert r["error"] is None, r["error"]
    assert r["passed"], f"missing={r['missing']} unexpected={r['unexpected']} classes={r['classification_results']}"
    assert not any(c["false_clear"] for c in r["classification_results"])
    assert r["reproducible"]
    assert r["evidence"]["findings"] == r["evidence"]["with_evidence"]


def test_scenario_count_and_every_rule_covered():
    assert len(sc.SCENARIOS) >= 50
    covered = {rule for s in sc.SCENARIOS for e in s["expected"].values() for rule in e["findings"]}
    covered |= {r for s in sc.SCENARIOS for r in s["project_findings"]}
    testable = {c for c, rd in RULES.items() if rd.phase != "workflow"}
    assert testable - covered == set(), f"rules without a golden scenario: {sorted(testable - covered)}"


@pytest.mark.parametrize(
    "effects,expected",
    [
        ([], "READY"),
        (["INFORMATIONAL"], "READY"),
        (["WARNING"], "AT_RISK"),
        (["WARNING", "REVIEW"], "NEEDS_REVIEW"),
        (["REVIEW", "BLOCKING", "WARNING"], "BLOCKED"),
        (["INFORMATIONAL", "BLOCKING"], "BLOCKED"),
    ],
)
def test_severity_precedence(effects, expected):
    assert classify_from_effects(effects) == expected


def _load_base(db, project, mutate=None):
    ds = sc.base()
    if mutate:
        mutate(ds)
    for rt in ("trade_partners", "activities", "rfis", "submittals", "materials", "deliveries"):
        if not ds[rt]:
            continue
        pipeline.commit_content(
            db, project, rt, json.dumps(ds[rt]).encode(), f"{rt}.json", actor="t", recalculate=False, store_file=False
        )


def test_historical_rule_versions_preserved(db, project):
    _load_base(db, project, lambda ds: ds["submittals"][0].update({"Status": "Approved as Noted"}))
    run_assessment(db, project.id, trigger="t1", reference_date=sc.R)
    f = db.execute(select(Finding).where(Finding.rule_code == "SUBMITTAL_APPROVED_AS_NOTED")).scalar_one()
    assert f.rule_version == 1 and f.condition_active
    update_rule_config(
        db, "SUBMITTAL_APPROVED_AS_NOTED", {"params": {"interpretation": "APPROVED"}}, "t", "explicit policy"
    )
    run_assessment(db, project.id, trigger="t2", reference_date=sc.R)
    db.refresh(f)
    assert not f.condition_active and f.status == "RESOLVED"  # cleared by configuration, not by a person
    act = db.execute(select(Activity)).scalar_one()
    history = (
        db.execute(
            select(ActivityAssessment).where(ActivityAssessment.activity_id == act.id).order_by(ActivityAssessment.id)
        )
        .scalars()
        .all()
    )
    assert [h.classification for h in history] == ["NEEDS_REVIEW", "READY"]
    assert json.loads(history[0].reasoning_json)["findings"][0]["rule_version"] == 1


def test_locked_rule_cannot_be_disabled_or_downgraded(db, project):
    from app.core.exceptions import ValidationFailedError

    with pytest.raises(ValidationFailedError):
        update_rule_config(db, "INSPECTION_FAILED", {"enabled": False}, "t", "attempt")
    with pytest.raises(ValidationFailedError):
        update_rule_config(db, "INSPECTION_FAILED", {"effect": "WARNING"}, "t", "attempt")


def test_unlocked_rule_disable_changes_outcome_with_new_version(db, project):
    _load_base(
        db, project, lambda ds: ds["rfis"][0].update({"Status": "Open", "Blocks Work": "No", "Due Date": sc.d(-1)})
    )
    run_assessment(db, project.id, trigger="t1", reference_date=sc.R)
    assert db.execute(select(Activity)).scalar_one().readiness_status == "AT_RISK"
    rv = update_rule_config(db, "RFI_OVERDUE", {"enabled": False}, "t", "project policy change")
    assert rv.version == 2
    run_assessment(db, project.id, trigger="t2", reference_date=sc.R)
    assert db.execute(select(Activity)).scalar_one().readiness_status == "READY"


def test_missing_information_never_ready(db, project):
    _load_base(db, project, lambda ds: [ds[k].clear() for k in ("submittals", "materials", "deliveries")])
    run_assessment(db, project.id, trigger="t", reference_date=sc.R)
    assert db.execute(select(Activity)).scalar_one().readiness_status == "NEEDS_REVIEW"


def test_finding_owner_unassigned_workflow_rule(db, project):
    _load_base(db, project, lambda ds: ds["submittals"][0].update({"Status": "Rejected"}))
    t0 = datetime(2026, 11, 16, 8)
    run_assessment(db, project.id, trigger="t1", reference_date=sc.R, now=t0)
    assert not db.execute(select(Finding).where(Finding.rule_code == "FINDING_OWNER_UNASSIGNED")).first()
    run_assessment(db, project.id, trigger="t2", reference_date=sc.R, now=t0 + timedelta(hours=49))
    f = db.execute(select(Finding).where(Finding.rule_code == "FINDING_OWNER_UNASSIGNED")).scalar_one()
    assert f.classification_effect == "INFORMATIONAL"
    assert db.execute(select(Activity)).scalar_one().readiness_status == "BLOCKED"
