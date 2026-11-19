"""Evidence integrity, human review workflow and the audit hash chain."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.core.exceptions import PermissionDeniedError, ValidationFailedError
from app.models import Activity, AuditEvent, Finding, SourceRecord, User
from app.services.audit.chain import GENESIS_HASH, append_event, verify_chain
from app.services.evaluation import scenarios as sc
from app.services.findings.lifecycle import apply_review
from app.services.readiness_engine.engine import run_assessment
from tests.test_rules import _load_base


@pytest.fixture
def blocked(db, project):
    _load_base(db, project, lambda ds: ds["rfis"][0].update({"Status": "Open", "Due Date": sc.d(3)}))
    run_assessment(db, project.id, trigger="t", reference_date=sc.R)
    db.commit()
    return db.execute(select(Finding).where(Finding.rule_code == "RFI_BLOCKING_OPEN")).scalar_one()


def _pe(db) -> User:
    return db.execute(select(User).where(User.email == "pe@example.com")).scalar_one()


# ------------------------------------------------------------------------------------------- evidence


def test_evidence_links_to_source_with_exact_quote_and_hash(db, blocked):
    ev = [e for e in blocked.evidence if e.evidence_type == "SOURCE_FIELD"]
    assert ev, "finding must carry source evidence"
    for e in ev:
        sr = db.get(SourceRecord, e.source_record_id)
        assert sr.external_id == "RFI-1"
        assert json.loads(sr.raw_payload_json)[e.field_name] == e.quoted_value  # exact quotation
        assert e.source_hash == sr.payload_sha256
    assert {e.field_name: e.quoted_value for e in ev} == {"Status": "Open", "Blocks Work": "Yes"}
    assert any(e.evidence_type == "RELATIONSHIP" for e in blocked.evidence)


def test_missing_provenance_produces_review_not_invented_evidence(db, project):
    _load_base(db, project)
    db.execute(select(Activity)).scalar_one().source_record_id = None
    db.commit()
    run_assessment(db, project.id, trigger="t", reference_date=sc.R)
    f = db.execute(select(Finding).where(Finding.rule_code == "MISSING_PROVENANCE")).scalar_one()
    assert f.classification_effect == "REVIEW"
    assert all(e.source_record_id is None for e in f.evidence)
    assert f.evidence[0].evidence_type == "MISSING_PROVENANCE"
    assert db.execute(select(Activity)).scalar_one().readiness_status == "NEEDS_REVIEW"


# --------------------------------------------------------------------------------------------- review


def test_valid_transitions_and_audit(db, blocked):
    user = _pe(db)
    before = db.query(AuditEvent).count()
    apply_review(db, blocked, "ACKNOWLEDGE", user)
    apply_review(db, blocked, "ASSIGN", user, "owner", user.id)
    apply_review(db, blocked, "START_PROGRESS", user)
    apply_review(db, blocked, "RESOLVE", user, "Engineer responded; awaiting log update")
    assert blocked.status == "RESOLVED" and blocked.assigned_owner_id == user.id
    assert db.query(AuditEvent).count() == before + 4
    assert verify_chain(db).valid


@pytest.mark.parametrize("path,action", [(["RESOLVE"], "ACKNOWLEDGE"), (["DISMISS"], "START_PROGRESS"), ([], "REOPEN")])
def test_invalid_transitions_rejected(db, blocked, path, action):
    user = _pe(db)
    for p in path:
        apply_review(db, blocked, p, user, "documented reason here")
    with pytest.raises(ValidationFailedError):
        apply_review(db, blocked, action, user, "documented reason here")


def test_resolution_and_dismissal_require_reasons(db, blocked):
    with pytest.raises(ValidationFailedError):
        apply_review(db, blocked, "DISMISS", _pe(db), "")


def test_review_permissions_enforced_server_side(db, blocked):
    foreman = User(display_name="F", email="f@example.com", role="TRADE_FOREMAN", active=True)
    db.add(foreman)
    db.flush()
    with pytest.raises(PermissionDeniedError):
        apply_review(db, blocked, "ACKNOWLEDGE", foreman)
    with pytest.raises(PermissionDeniedError):
        apply_review(db, blocked, "ACKNOWLEDGE", None)


def test_review_never_changes_classification_and_recalculation_reopens(db, project, blocked):
    apply_review(db, blocked, "RESOLVE", _pe(db), "Marked resolved without changing data")
    db.commit()
    act = db.execute(select(Activity)).scalar_one()
    assert act.readiness_status == "BLOCKED"
    run_assessment(db, project.id, trigger="t2", reference_date=sc.R)
    db.refresh(blocked)
    assert blocked.status == "REOPENED" and blocked.condition_active
    apply_review(db, blocked, "DISMISS", _pe(db), "Dismissed by reviewer for the demo")
    run_assessment(db, project.id, trigger="t3", reference_date=sc.R)
    assert db.execute(select(Activity)).scalar_one().readiness_status == "BLOCKED"
    assert db.query(Finding).count() >= 1  # status changes never delete findings


# ---------------------------------------------------------------------------------------------- audit


def _chain(db, n=4):
    for i in range(n):
        append_event(db, actor="t", action="TEST", entity_type="x", entity_id=i, payload={"i": i})
    db.commit()


def test_chain_verifies_from_genesis(db):
    _chain(db)
    v = verify_chain(db)
    first = db.execute(select(AuditEvent).order_by(AuditEvent.sequence_number)).scalars().first()
    assert v.valid and v.events_checked == 4 and first.previous_hash == GENESIS_HASH


def test_modified_event_detected(db):
    _chain(db)
    ev = db.execute(select(AuditEvent).where(AuditEvent.sequence_number == 2)).scalar_one()
    ev.event_payload = json.dumps({"i": 999})
    db.commit()
    v = verify_chain(db)
    assert not v.valid and {"sequence_number": 2, "problem": "HASH_MISMATCH"}.items() <= v.problems[0].items()


def test_deleted_event_detected(db):
    _chain(db)
    db.delete(db.execute(select(AuditEvent).where(AuditEvent.sequence_number == 2)).scalar_one())
    db.commit()
    problems = {p["problem"] for p in verify_chain(db).problems}
    assert {"SEQUENCE_GAP", "BROKEN_LINK"} <= problems


def test_invalid_hash_detected(db):
    _chain(db)
    ev = db.execute(select(AuditEvent).where(AuditEvent.sequence_number == 3)).scalar_one()
    ev.event_hash = "0" * 64
    db.commit()
    problems = {(p["sequence_number"], p["problem"]) for p in verify_chain(db).problems}
    assert (3, "HASH_MISMATCH") in problems and (4, "BROKEN_LINK") in problems


def test_reordered_events_detected(db):
    _chain(db)
    a = db.execute(select(AuditEvent).where(AuditEvent.sequence_number == 2)).scalar_one()
    b = db.execute(select(AuditEvent).where(AuditEvent.sequence_number == 3)).scalar_one()
    a.sequence_number, b.sequence_number = 99, 2
    db.flush()
    a.sequence_number = 3
    db.commit()
    assert not verify_chain(db).valid
