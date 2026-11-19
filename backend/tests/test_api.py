"""API integration tests against the seeded Harbor Point dataset."""

from __future__ import annotations

from tests.conftest import BSA, FOREMAN, PE


def _act(client, code):
    items = client.get("/api/projects/1/activities", params={"search": code}).json()["items"]
    return next(a for a in items if a["activity_code"] == code)


def test_health_and_openapi(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    spec = client.get("/openapi.json").json()
    for path in (
        "/api/projects/{project_id}/lookahead",
        "/api/findings/{finding_id}/resolve",
        "/api/audit/verify",
        "/api/roi/calculate",
        "/api/evaluations/run",
        "/api/ai/extract-note",
        "/api/rules/{rule_code}/configuration",
        "/api/projects/{project_id}/data-quality/orphans",
        "/api/imports/templates/{record_type}",
    ):
        assert path in spec["paths"]


def test_projects_and_missing_entities(client):
    projects = client.get("/api/projects").json()
    assert projects[0]["project_code"] == "HPT-001" and projects[0]["total_activities"] == 30
    assert client.get("/api/projects/999").status_code == 404
    assert client.get("/api/activities/999").status_code == 404
    assert client.get("/api/findings/99999").status_code == 404
    assert client.get("/api/rules/NOPE").status_code == 404


def test_demo_story_act_104(client):
    a = _act(client, "ACT-104")
    assert a["readiness_status"] == "BLOCKED"
    detail = client.get(f"/api/activities/{a['id']}").json()
    assert {r["rfi_number"] for r in detail["rfis"]} == {"RFI-042"}
    assert {s["submittal_number"] for s in detail["submittals"]} == {"SUB-019"}
    assert detail["materials"][0]["deliveries"][0]["delivery_code"] == "DEL-007"
    assert detail["materials"][0]["deliveries"][0]["provenance"]["source_system"] == "LOGISTICS"
    rules = {f["rule_code"] for f in detail["findings"] if f["condition_active"]}
    assert rules == {"RFI_BLOCKING_OPEN", "SUBMITTAL_AWAITING_REVIEW", "DELIVERY_LATE"}
    assert "does not authorize construction work" in detail["disclaimer"]
    assert detail["readiness"]["latest_reasoning"]["classification"] == "BLOCKED"


def test_lookahead_filters(client):
    all_items = client.get("/api/projects/1/lookahead").json()["items"]
    assert all(i["status"] != "COMPLETE" for i in all_items)
    mech = client.get("/api/projects/1/lookahead", params={"trade": "MECHANICAL"}).json()["items"]
    assert mech and all(i["trade_type"] == "MECHANICAL" for i in mech)
    ready = client.get("/api/projects/1/lookahead", params={"readiness": "READY"}).json()["items"]
    assert {i["activity_code"] for i in ready} == {"ACT-107", "ACT-108", "ACT-109", "ACT-115", "ACT-129", "ACT-130"}
    narrow = client.get("/api/projects/1/lookahead", params={"start": "2026-11-17", "end": "2026-11-18"}).json()[
        "items"
    ]
    assert {i["activity_code"] for i in narrow} == {"ACT-107", "ACT-109", "ACT-129", "ACT-108", "ACT-115"}
    assert (
        client.get("/api/projects/1/lookahead", params={"start": "2026-12-01", "end": "2026-11-01"}).status_code == 422
    )


def test_findings_pagination_filters_and_csv(client):
    page1 = client.get("/api/projects/1/findings", params={"page_size": 5}).json()
    page2 = client.get("/api/projects/1/findings", params={"page_size": 5, "page": 2}).json()
    assert page1["total"] == page2["total"] and len(page1["items"]) == 5
    assert {f["id"] for f in page1["items"]}.isdisjoint({f["id"] for f in page2["items"]})
    crit = client.get("/api/projects/1/findings", params={"severity": "CRITICAL"}).json()["items"]
    assert crit and all(f["severity"] == "CRITICAL" for f in crit)
    assert client.get("/api/projects/1/findings", params={"sort": "bogus"}).status_code == 422
    csv_text = client.get("/api/projects/1/findings/export.csv").text
    assert csv_text.startswith("finding_id,activity,rule_code")


def test_finding_detail_has_evidence_and_rule_version(client):
    fid = client.get("/api/projects/1/findings", params={"rule_code": "INSPECTION_FAILED"}).json()["items"][0]["id"]
    d = client.get(f"/api/findings/{fid}").json()
    assert d["rule_version"]["version"] == 1
    ev = [e for e in d["evidence"] if e["field_name"] == "Result"]
    assert ev[0]["quoted_value"] == "Failed" and ev[0]["source_filename"] == "qaqc_inspection_log.csv"


def test_review_endpoints_status_codes(client):
    fid = client.get("/api/projects/1/findings", params={"rule_code": "OWNER_MISSING"}).json()["items"][0]["id"]
    assert client.post(f"/api/findings/{fid}/review", json={"action": "ACKNOWLEDGE"}).status_code == 403
    assert (
        client.post(f"/api/findings/{fid}/review", json={"action": "ACKNOWLEDGE"}, headers=FOREMAN).status_code == 403
    )
    assert client.post(f"/api/findings/{fid}/review", json={"action": "EXPLODE"}, headers=PE).status_code == 422
    r = client.post(f"/api/findings/{fid}/assign", json={"owner_id": 7, "comment": "Hannah to follow up"}, headers=PE)
    assert r.status_code == 200 and r.json()["finding"]["assigned_owner_name"] == "Hannah Cole"
    assert client.post(f"/api/findings/{fid}/review", json={"action": "ACKNOWLEDGE"}, headers=PE).status_code == 200
    assert client.post(f"/api/findings/{fid}/reopen", json={"comment": "nope"}, headers=PE).status_code == 422
    assert (
        client.post(
            f"/api/findings/{fid}/resolve", json={"comment": "Owner assigned in schedule update"}, headers=PE
        ).status_code
        == 200
    )
    assert client.get("/api/audit/verify").json()["valid"] is True


def test_import_preview_commit_and_idempotency(client):
    csv = b"RFI Number,Subject,Status,Due Date,Blocks Work,Related Activities\nRFI-077,API test,Open,2026-12-01,No,ACT-107\n"
    files = {"file": ("api.csv", csv, "text/csv")}
    assert client.post("/api/projects/1/imports/preview", data={"record_type": "rfis"}, files=files).status_code == 403
    p = client.post("/api/projects/1/imports/preview", data={"record_type": "rfis"}, files=files, headers=PE).json()
    assert p["counts"]["NEW"] == 1 and p["can_commit"]
    c = client.post("/api/projects/1/imports/commit", json={"preview_token": p["preview_token"]}, headers=PE).json()
    assert c["idempotent"] is False and c["assessment_run_id"]
    p2 = client.post("/api/projects/1/imports/preview", data={"record_type": "rfis"}, files=files, headers=PE).json()
    assert p2["already_imported"] is True
    c2 = client.post("/api/projects/1/imports/commit", json={"preview_token": p2["preview_token"]}, headers=PE).json()
    assert c2["idempotent"] is True
    detail = client.get(f"/api/imports/{c['import']['id']}").json()
    assert detail["records"][0]["external_id"] == "RFI-077"
    assert client.get("/api/imports/templates/rfis").text.startswith("RFI Number,")
    assert client.get("/api/imports/templates/nope").status_code == 404
    assert (
        client.post(
            "/api/projects/1/imports/preview",
            data={"record_type": "rfis"},
            files={"file": ("x.exe", b"MZ", "application/octet-stream")},
            headers=PE,
        ).status_code
        == 422
    )


def test_rule_configuration_permissions(client):
    body = {"params": {"stale_after_days": 45}, "reason": "Project tolerates longer RFI silence"}
    assert client.post("/api/rules/STALE_RECORD/configuration", json=body, headers=PE).status_code == 403
    r = client.post("/api/rules/STALE_RECORD/configuration", json=body, headers=BSA)
    assert r.status_code == 200 and r.json()["version"] == 2
    assert (
        client.post(
            "/api/rules/INSPECTION_FAILED/configuration",
            json={"enabled": False, "reason": "try to disable"},
            headers=BSA,
        ).status_code
        == 422
    )
    assert client.get("/api/rules/STALE_RECORD").json()["versions"][0]["version"] == 2


def test_data_quality_and_metrics(client):
    dq = client.get("/api/projects/1/data-quality").json()
    assert {d["dimension"] for d in dq["dimensions"]} == {
        "completeness",
        "validity",
        "consistency",
        "uniqueness",
        "referential_integrity",
        "timeliness",
        "provenance",
    }
    integ = client.get("/api/projects/1/data-quality/integration").json()
    assert "AMBIGUOUS_REFERENCE" in integ["exception_counts"]
    m = client.get("/api/projects/1/metrics").json()
    assert m["activities_total"] == 30 and m["evidence_coverage"] == 1.0
    assert sum(m["readiness_distribution"].values()) == 26


def test_roi(client):
    body = {
        "weekly_activities": 100,
        "current_minutes_per_activity": 12,
        "expected_minutes_after": 6,
        "working_weeks": 50,
        "loaded_hourly_cost": 80,
        "adoption_pct": 50,
        "implementation_cost": 20000,
        "annual_operating_cost": 5000,
    }
    r = client.post("/api/roi/calculate", json=body).json()
    # 100 activities x (6 min / 60) x 50 weeks x 50% adoption = 250 h; x $80 = $20,000; - $5,000 opex
    assert r["annual_hours_recovered"] == 250.0 and r["annual_labor_capacity_value"] == 20000
    assert r["net_annual_value"] == 15000 and r["first_year_net_benefit"] == -5000 and len(r["sensitivity"]) == 16
    assert client.post("/api/roi/calculate", json={**body, "adoption_pct": 150}).status_code == 422
    assert "Scenario estimate" in client.post("/api/roi/export.csv", json=body).text


def test_ai_endpoints_degrade_safely(client):
    assert client.get("/api/ai/status").json()["available"] is False
    fid = client.get("/api/projects/1/findings").json()["items"][0]["id"]
    r = client.post("/api/ai/explain-finding", json={"finding_id": fid}).json()
    assert r["mode"] == "TEMPLATE" and r["source_evidence"]
    assert (
        client.post("/api/ai/extract-note", json={"project_id": 1, "note": "test note"}, headers=PE).status_code == 422
    )


def test_errors_never_leak_stack_traces(client):
    r = client.get("/api/projects/abc")
    assert r.status_code == 422 and "Traceback" not in r.text
