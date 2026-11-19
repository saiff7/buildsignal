"""Normalisation and entity resolution."""

from __future__ import annotations

import json
from datetime import date, datetime

import pytest
from sqlalchemy import select

from app.models import ActivityRfi, Delivery, IdMapping, UnresolvedReference
from app.services.ingestion import pipeline
from app.services.normalization.normalizers import (
    NormalizationError,
    normalize_enum,
    normalize_trade,
    parse_bool,
    parse_date,
    parse_datetime,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2026-11-19", date(2026, 11, 19)),
        ("11/19/2026", date(2026, 11, 19)),
        ("19-Nov-2026", date(2026, 11, 19)),
        ("2026-11-19T00:00:00", date(2026, 11, 19)),
    ],
)
def test_date_normalisation(raw, expected):
    assert parse_date(raw) == expected


def test_invalid_date_raises():
    with pytest.raises(NormalizationError):
        parse_date("next Tuesday")


def test_timestamp_normalised_to_naive_utc():
    assert parse_datetime("2026-11-19T10:00:00-05:00") == datetime(2026, 11, 19, 15, 0)


@pytest.mark.parametrize(
    "enum,raw,expected",
    [
        ("submittal_status", "Approved as Noted", "APPROVED_AS_NOTED"),
        ("submittal_status", "R&R", "REVISE_RESUBMIT"),
        ("submittal_status", "who knows", "UNKNOWN"),
        ("delivery_status", "partially delivered", "PARTIAL"),
        ("inspection_result", "Failed", "FAIL"),
        ("activity_status", "in progress", "IN_PROGRESS"),
    ],
)
def test_status_normalisation(enum, raw, expected):
    assert normalize_enum(enum, raw) == expected


def test_unknown_activity_status_rejected_not_guessed():
    with pytest.raises(NormalizationError):
        normalize_enum("activity_status", "kinda started")


def test_bool_and_trade():
    assert parse_bool("Y") is True and parse_bool("no") is False
    assert normalize_trade("Curtain Wall") == "CURTAIN_WALL"


def _load(db, project, rows: dict):
    for rt, data in rows.items():
        pipeline.commit_content(
            db, project, rt, json.dumps(data).encode(), f"{rt}.json", actor="t", recalculate=False, store_file=False
        )


ACT = [{"Activity ID": "ACT-1", "Description": "d", "Status": "Not Started", "Schedule ID": "P6-0001"}]


def test_exact_and_external_reference_matching(db, project):
    _load(
        db,
        project,
        {
            "activities": ACT,
            "rfis": [
                {"RFI Number": "RFI-1", "Subject": "s", "Status": "Open", "Related Activities": "ACT-1"},
                {"RFI Number": "RFI-2", "Subject": "s", "Status": "Open", "Related Activities": "P6-0001"},
            ],
        },
    )
    links = {link.match_method: link.confidence for link in db.execute(select(ActivityRfi)).scalars()}
    assert links == {"EXACT_ID": 1.0, "EXTERNAL_REFERENCE": 0.95}


def test_documented_project_mapping(db, project):
    db.add(
        IdMapping(
            project_id=project.id,
            record_type="materials",
            source_system="LOGISTICS",
            external_value="TAG-9",
            canonical_value="MAT-1",
        )
    )
    db.commit()
    _load(db, project, {"materials": [{"Material Code": "MAT-1", "Description": "m"}]})
    pipeline.commit_content(
        db,
        project,
        "deliveries",
        json.dumps([{"Delivery ID": "DEL-1", "Material Ref": "TAG-9", "Status": "Scheduled"}]).encode(),
        "d.json",
        actor="t",
        source_system="LOGISTICS",
        recalculate=False,
        store_file=False,
    )
    assert db.execute(select(Delivery)).scalar_one().material_id is not None


def test_ambiguous_match_is_never_connected(db, project):
    _load(
        db,
        project,
        {
            "materials": [
                {"Material Code": "MAT-1", "Description": "a", "PO Number": "PO-1"},
                {"Material Code": "MAT-2", "Description": "b", "PO Number": "PO-1"},
            ],
            "deliveries": [{"Delivery ID": "DEL-1", "Material Ref": "PO-1", "Status": "Scheduled"}],
        },
    )
    assert db.execute(select(Delivery)).scalar_one().material_id is None
    u = db.execute(select(UnresolvedReference)).scalar_one()
    assert u.reason == "AMBIGUOUS" and len(json.loads(u.candidates_json)) == 2


def test_unresolved_reference_recorded_and_resolves_later(db, project):
    _load(
        db,
        project,
        {"rfis": [{"RFI Number": "RFI-1", "Subject": "s", "Status": "Open", "Related Activities": "ACT-1"}]},
    )
    assert db.execute(select(UnresolvedReference)).scalar_one().reason == "NOT_FOUND"
    _load(db, project, {"activities": ACT})  # import order does not matter: references re-resolve
    assert db.execute(select(UnresolvedReference)).first() is None
    assert db.execute(select(ActivityRfi)).scalar_one()


def test_self_dependency_rejected(db, project):
    a = pipeline.analyze(db, project, "dependencies", b"Predecessor,Successor\nACT-1,ACT-1\n", "d.csv")
    assert a.rows[0].errors[0].code == "SELF_DEPENDENCY"
