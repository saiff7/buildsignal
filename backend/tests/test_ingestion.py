"""Ingestion: parsing, validation, idempotency, revisions, rollback and file security."""

from __future__ import annotations

import io
import json

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.core.exceptions import AppError, ValidationFailedError
from app.models import ImportRowError, Rfi, SourceFile, SourceRecord, Submittal
from app.services.ingestion import parsers, pipeline

RFI_CSV = (
    b"RFI Number,Subject,Status,Due Date,Blocks Work,Related Activities\nRFI-1,Clarify,Open,2026-11-30,Yes,ACT-1\n"
)


def _commit(db, project, rt, content, name="f.csv", **kw):
    return pipeline.commit_content(
        db, project, rt, content, name, actor="test", recalculate=False, store_file=False, **kw
    )


def test_csv_parsing_and_provenance(db, project):
    res = _commit(db, project, "rfis", RFI_CSV)
    assert res.counts["NEW"] == 1
    rfi = db.execute(select(Rfi)).scalar_one()
    assert rfi.status == "OPEN" and rfi.blocks_work is True
    sr = db.get(SourceRecord, rfi.source_record_id)
    assert sr.source_locator == "row 2" and sr.original_row_number == 2
    assert json.loads(sr.raw_payload_json)["Status"] == "Open"
    assert sr.source_file.sha256 == res.source_file.sha256 and len(sr.payload_sha256) == 64


def test_json_parsing_with_pointer(db, project):
    content = json.dumps({"records": [{"RFI Number": "RFI-7", "Subject": "s", "Status": "Closed"}]}).encode()
    _commit(db, project, "rfis", content, "r.json")
    sr = db.execute(select(SourceRecord)).scalar_one()
    assert sr.source_locator == "/records/0"


def test_xlsx_parsing(db, project):
    wb = Workbook()
    ws = wb.active
    ws.title = "Log"
    ws.append(["Submittal Number", "Title", "Revision", "Status", "Required Date"])
    from datetime import date

    ws.append(["SUB-1", "Data", 2, "Approved as Noted", date(2026, 11, 20)])
    buf = io.BytesIO()
    wb.save(buf)
    _commit(db, project, "submittals", buf.getvalue(), "s.xlsx")
    s = db.execute(select(Submittal)).scalar_one()
    assert s.status == "APPROVED_AS_NOTED" and s.revision == 2 and s.required_date.isoformat() == "2026-11-20"
    assert db.execute(select(SourceRecord)).scalar_one().source_locator == "Log!A2"


def test_required_fields_invalid_dates_and_enums_rejected(db, project):
    content = (
        b"RFI Number,Subject,Status,Due Date,Blocks Work\n"
        b"RFI-1,ok,Open,2026-11-30,No\n"
        b"RFI-2,,Open,2026-11-30,No\n"
        b"RFI-3,ok,Sideways,2026-11-30,No\n"
        b"RFI-4,ok,Open,31/31/2026,No\n"
    )
    a = pipeline.analyze(db, project, "rfis", content, "x.csv")
    codes = {e.code for r in a.rows for e in r.errors}
    assert {"REQUIRED_FIELD_MISSING", "INVALID_ENUM", "INVALID_DATE"} <= codes
    res = _commit(db, project, "rfis", content)
    assert res.counts == {"NEW": 1, "UPDATE": 0, "UNCHANGED": 0, "CONFLICT": 0, "STALE": 0, "REJECTED": 3}
    errors = db.execute(select(ImportRowError)).scalars().all()
    assert {e.row_number for e in errors} == {3, 4, 5}
    assert all("31/31" not in e.message for e in errors)  # invalid raw values are not persisted


def test_missing_required_column_rejects_file(db, project):
    a = pipeline.analyze(db, project, "rfis", b"Subject,Status\nx,Open\n", "x.csv")
    assert a.file_errors and "RFI Number" in a.file_errors[0]
    with pytest.raises(ValidationFailedError):
        _commit(db, project, "rfis", b"Subject,Status\nx,Open\n")


def test_header_aliases_are_explicit(db, project):
    a = pipeline.analyze(db, project, "rfis", b"RFI #,Title,Status,Ball In Court\nRFI-1,s,Open,EOR\n", "x.csv")
    m = a.mapping.as_dict()
    assert {x["canonical_field"] for x in m["mapped"]} == {"rfi_number", "subject", "status", "responsible_party"}
    assert all(x["method"] == "ALIAS" for x in m["mapped"] if x["source_header"] != "Status")


def test_duplicate_file_hash_is_idempotent(db, project):
    first = _commit(db, project, "rfis", RFI_CSV)
    second = _commit(db, project, "rfis", RFI_CSV)
    assert second.idempotent and second.source_file.id == first.source_file.id
    assert db.execute(select(func.count()).select_from(SourceRecord)).scalar() == 1
    assert db.execute(select(func.count()).select_from(SourceFile)).scalar() == 1


def test_duplicate_ids_within_file_rejected(db, project):
    content = RFI_CSV + b"RFI-1,Again,Closed,2026-11-30,No,ACT-1\n"
    res = _commit(db, project, "rfis", content)
    assert res.counts["NEW"] == 1 and res.counts["REJECTED"] == 1
    assert db.execute(select(ImportRowError)).scalar_one().error_code == "DUPLICATE_IN_FILE"


def test_revision_policy_update_conflict_stale(db, project):
    def sub(rev, status, ts):
        return json.dumps(
            [{"Submittal Number": "SUB-1", "Title": "t", "Revision": rev, "Status": status, "Last Modified": ts}]
        ).encode()

    _commit(db, project, "submittals", sub(1, "Under Review", "2026-11-01"), "a.json")
    assert _commit(db, project, "submittals", sub(1, "Rejected", "2026-11-02"), "b.json").counts["CONFLICT"] == 1
    assert db.execute(select(Submittal)).scalar_one().status == "UNDER_REVIEW"  # conflict never overwrites
    assert _commit(db, project, "submittals", sub(2, "Approved", "2026-11-03"), "c.json").counts["UPDATE"] == 1
    assert db.execute(select(Submittal)).scalar_one().status == "APPROVED"
    assert _commit(db, project, "submittals", sub(2, "Approved", "2026-11-04"), "d.json").counts["UNCHANGED"] == 1
    assert _commit(db, project, "submittals", sub(1, "Under Review", "2026-10-01"), "e.json").counts["STALE"] == 1
    assert db.execute(select(Submittal)).scalar_one().status == "APPROVED"  # stale revision never applied
    statuses = [s.apply_status for s in db.execute(select(SourceRecord).order_by(SourceRecord.id)).scalars()]
    assert statuses == ["SUPERSEDED", "CONFLICT", "APPLIED", "UNCHANGED", "STALE"]


def test_import_rollback_on_failure(db, project, monkeypatch):
    import app.services.entity_resolution.resolver as resolver

    def boom(*_a, **_k):
        raise RuntimeError("simulated failure during resolution")

    monkeypatch.setattr(resolver, "resolve_project", boom)
    with pytest.raises(AppError) as exc:
        _commit(db, project, "rfis", RFI_CSV)
    assert exc.value.code == "import_failed"
    assert db.execute(select(func.count()).select_from(Rfi)).scalar() == 0
    assert db.execute(select(func.count()).select_from(SourceRecord)).scalar() == 0
    failed = db.execute(select(SourceFile)).scalar_one()
    assert failed.import_status == "FAILED"


@pytest.mark.parametrize(
    "name,content,code",
    [
        ("a.exe", b"x", "unsupported_file_type"),
        ("noext", b"x", "unsupported_file_type"),
        ("a.csv", b"", "empty_file"),
        ("a.xlsx", b"not a zip", "invalid_signature"),
        ("a.csv", b"PK\x03\x04binary", "invalid_signature"),
        ("a.csv", b"\xff\xfe\xfa bad", "invalid_encoding"),
        ("a.json", b"{not json", "malformed_json"),
    ],
)
def test_file_security_validation(db, project, name, content, code):
    with pytest.raises(ValidationFailedError) as exc:
        pipeline.analyze(db, project, "rfis", content, name)
    assert exc.value.code == code


def test_upload_size_limit(db, project, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0.0001)
    with pytest.raises(ValidationFailedError) as exc:
        pipeline.analyze(db, project, "rfis", RFI_CSV * 20, "a.csv")
    assert exc.value.code == "file_too_large"


def test_path_traversal_filename_is_neutralised():
    assert parsers.safe_display_name("../../etc/passwd.csv") == "passwd.csv"
    assert parsers.safe_display_name("..\\..\\win.csv") == "win.csv"
    assert parsers.detect_extension("../../x.CSV") == "csv"


def test_stored_filename_is_server_generated(db, project):
    res = pipeline.commit_content(db, project, "rfis", RFI_CSV, "../../../tmp/evil.csv", actor="t", recalculate=False)
    assert res.source_file.original_filename == "evil.csv"
    assert "/" not in res.source_file.stored_filename and res.source_file.stored_filename.endswith(".csv")
    assert len(res.source_file.stored_filename) == 36
