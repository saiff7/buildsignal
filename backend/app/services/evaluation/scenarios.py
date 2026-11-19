"""Golden ground-truth scenarios for the deterministic readiness engine.

Each scenario starts from a small, fully-satisfied baseline dataset (expressed as raw source rows with
external headers, exactly as an export would contain them), applies one or more mutations, and states the
*hand-written* expected findings and classification for every assessable activity. Expectations are never
derived from engine output.

Baseline (reference date R = 2026-11-16):
  ACT-1  MECHANICAL, WA-1, TP-A (active), owner pe@example.com, planned R+5 .. R+10, Not Started
  RFI-1  Closed, blocks work = Yes, related ACT-1
  SUB-1  rev 1 Approved, reviewer present, required R+1, related ACT-1
  MAT-1  qty 10 EA, required on site R+4, PO-1, released against SUB-1 rev 1, related ACT-1
  DEL-1  MAT-1, Delivered R-1, qty 10, ASN-1
Profiles: MECHANICAL (submittal+material), PLUMBING (submittal+material+inspection),
          GENERAL_CONDITIONS (nothing; trade partner not required). No profile for ELEVATOR.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

DATASET_VERSION = "golden-scenarios-1.0.0"
R = date(2026, 11, 16)


def d(n: int | None) -> str:
    return "" if n is None else (R + timedelta(days=n)).isoformat()


def ts(n: int) -> str:
    return (R + timedelta(days=n)).isoformat() + "T12:00:00Z"


def base() -> dict[str, list[dict[str, Any]]]:
    return {
        "trade_partners": [
            {
                "Company Code": "TP-A",
                "Company Name": "Alpha Mechanical (fictional)",
                "Trade": "Mechanical",
                "Status": "Active",
                "Revision": 0,
                "Last Modified": ts(-30),
            },
            {
                "Company Code": "TP-X",
                "Company Name": "Dormant Fire (fictional)",
                "Trade": "Plumbing",
                "Status": "Inactive",
                "Revision": 0,
                "Last Modified": ts(-30),
            },
        ],
        "activities": [act("ACT-1", "Mechanical", 5, 10)],
        "dependencies": [],
        "rfis": [
            {
                "RFI Number": "RFI-1",
                "Subject": "Support detail",
                "Status": "Closed",
                "Submitted Date": d(-10),
                "Due Date": d(-2),
                "Response Date": d(-3),
                "Responsible Party": "Engineer of Record",
                "Blocks Work": "Yes",
                "Related Activities": "ACT-1",
                "External Reference": "X-RFI-1",
                "Revision": 0,
                "Last Modified": ts(-2),
            }
        ],
        "submittals": [
            {
                "Submittal Number": "SUB-1",
                "Title": "Product data",
                "Spec Section": "23 00 00",
                "Revision": 1,
                "Status": "Approved",
                "Submitted Date": d(-20),
                "Required Date": d(1),
                "Review Date": d(-10),
                "Reviewer": "Engineer of Record",
                "Related Activities": "ACT-1",
                "External Reference": "X-SUB-1",
                "Last Modified": ts(-2),
            }
        ],
        "materials": [mat("MAT-1", "PO-1")],
        "deliveries": [dl("DEL-1", "MAT-1", -1, -1, "Delivered", 10, "ASN-1")],
        "inspections": [],
    }


def act(
    code: str,
    trade: str,
    start: int | None,
    finish: int | None,
    status: str = "Not Started",
    owner: str = "pe@example.com",
    company: str = "TP-A",
    area: str = "WA-1",
    a_start: int | None = None,
    a_finish: int | None = None,
) -> dict:
    return {
        "Activity ID": code,
        "Description": f"{code} work",
        "Trade": trade,
        "Area Code": area,
        "Company": company,
        "Owner Email": owner,
        "Start": d(start),
        "Finish": d(finish),
        "Actual Start": d(a_start),
        "Actual Finish": d(a_finish),
        "Status": status,
        "Priority": "Normal",
        "Schedule ID": f"S-{code}",
        "Constraint RFIs": "",
        "Revision": 0,
        "Last Modified": ts(-2),
    }


def mat(code: str, po: str, related: str = "ACT-1") -> dict:
    return {
        "Material Code": code,
        "Description": f"{code} material",
        "Supplier": "Supplier (fictional)",
        "Quantity": 10,
        "Unit": "EA",
        "Required On Site": d(4),
        "Criticality": "High",
        "Related Activities": related,
        "Submittal Ref": "SUB-1",
        "Submittal Rev": 1,
        "PO Number": po,
        "Revision": 0,
        "Last Modified": ts(-2),
    }


def dl(
    code: str, ref: str, expected: int | None, actual: int | None, status: str, qty: float, asn: str, last: int = -2
) -> dict:
    return {
        "Delivery ID": code,
        "Material Ref": ref,
        "Expected Date": d(expected),
        "Actual Date": d(actual),
        "Status": status,
        "Qty Received": qty,
        "Delivery Reference": asn,
        "Revision": 0,
        "Last Modified": ts(last),
    }


def ins(status: str, sched: int | None, completed: int | None, result: str) -> dict:
    return {
        "Inspection ID": "INS-1",
        "Type": "Pressure test",
        "Area Code": "WA-1",
        "Required Date": d(4),
        "Scheduled Date": d(sched),
        "Completed Date": d(completed),
        "Status": status,
        "Result": result,
        "Inspector": "Inspector (fictional)",
        "Related Activities": "ACT-1",
        "Revision": 0,
        "Last Modified": ts(-2),
    }


def gc(code: str = "ACT-0", start: int = 1, finish: int = 4, status: str = "Not Started", **kw) -> dict:
    return act(code, "General Conditions", start, finish, status, company="", **kw)


Mutation = Callable[[dict], None]


def _set(rt: str, idx: int, **fields) -> Mutation:
    def m(ds: dict) -> None:
        ds[rt][idx].update({k.replace("_", " "): v for k, v in fields.items()})

    return m


def _upd(rt: str, idx: int, values: dict) -> Mutation:
    def m(ds: dict) -> None:
        ds[rt][idx].update(values)

    return m


def _add(rt: str, row: dict) -> Mutation:
    def m(ds: dict) -> None:
        ds[rt].append(row)

    return m


def _clear(*rts: str) -> Mutation:
    def m(ds: dict) -> None:
        for rt in rts:
            ds[rt] = []

    return m


def _plumbing_with(inspection: dict | None) -> Mutation:
    def m(ds: dict) -> None:
        ds["activities"][0]["Trade"] = "Plumbing"
        if inspection:
            ds["inspections"] = [inspection]

    return m


SCENARIOS: list[dict[str, Any]] = []


def S(
    sid: str,
    name: str,
    category: str,
    mutations: list[Mutation],
    expected: dict[str, tuple[str | None, list[str]]],
    project: list[str] | None = None,
    critical: bool = False,
    extra_files: list[tuple[str, str, list[dict]]] | None = None,
    rule_overrides: dict[str, dict] | None = None,
    post_load: str | None = None,
) -> None:
    SCENARIOS.append(
        {
            "id": sid,
            "name": name,
            "category": category,
            "critical": critical,
            "mutations": mutations,
            "expected": {k: {"classification": v[0], "findings": sorted(v[1])} for k, v in expected.items()},
            "project_findings": sorted(project or []),
            "extra_files": extra_files or [],
            "rule_overrides": rule_overrides or {},
            "post_load": post_load,
        }
    )


READY = ("READY", [])

# ---- normal and RFI cases
S("S01", "Complete activity with every configured record satisfied", "normal", [], {"ACT-1": READY}, critical=True)
S(
    "S02",
    "Open RFI explicitly blocking work",
    "rfi",
    [_upd("rfis", 0, {"Status": "Open", "Due Date": d(3), "Response Date": ""})],
    {"ACT-1": ("BLOCKED", ["RFI_BLOCKING_OPEN"])},
    critical=True,
)
S(
    "S03",
    "Open non-blocking RFI that is not overdue (false-positive guard)",
    "false_positive",
    [_upd("rfis", 0, {"Status": "Open", "Blocks Work": "No", "Due Date": d(3), "Response Date": ""})],
    {"ACT-1": READY},
)
S(
    "S04",
    "Overdue non-blocking RFI",
    "rfi",
    [_upd("rfis", 0, {"Status": "Open", "Blocks Work": "No", "Due Date": d(-1), "Response Date": ""})],
    {"ACT-1": ("AT_RISK", ["RFI_OVERDUE"])},
)
S(
    "S05",
    "Overdue blocking RFI",
    "multiple",
    [_upd("rfis", 0, {"Status": "Open", "Due Date": d(-1), "Response Date": ""})],
    {"ACT-1": ("BLOCKED", ["RFI_BLOCKING_OPEN", "RFI_OVERDUE"])},
    critical=True,
)
S(
    "S06",
    "Open RFI without responsible party",
    "rfi",
    [
        _upd(
            "rfis",
            0,
            {"Status": "Open", "Blocks Work": "No", "Due Date": d(3), "Response Date": "", "Responsible Party": ""},
        )
    ],
    {"ACT-1": ("NEEDS_REVIEW", ["RFI_NO_RESPONSIBLE_PARTY"])},
)
S(
    "S07",
    "Closed RFI with blank responsible party (false-positive guard)",
    "false_positive",
    [_upd("rfis", 0, {"Responsible Party": ""})],
    {"ACT-1": READY},
)
S(
    "S08",
    "RFI references a nonexistent activity",
    "orphan",
    [
        _add(
            "rfis",
            {
                "RFI Number": "RFI-2",
                "Subject": "Orphan",
                "Status": "Open",
                "Due Date": d(5),
                "Responsible Party": "EOR",
                "Blocks Work": "No",
                "Related Activities": "ACT-9",
                "Revision": 0,
                "Last Modified": ts(-1),
            },
        )
    ],
    {"ACT-1": READY},
    project=["RFI_NO_LINKED_ACTIVITY", "REFERENCE_UNRESOLVED"],
)
S(
    "S09",
    "Same RFI revision reported Open and Closed by two systems",
    "conflict",
    [_upd("rfis", 0, {"Status": "Open", "Blocks Work": "No", "Due Date": d(3), "Response Date": ""})],
    {"ACT-1": ("NEEDS_REVIEW", ["RFI_STATUS_CONFLICT"])},
    critical=True,
    extra_files=[
        (
            "rfis",
            "FIELD_COORDINATION",
            [
                {
                    "RFI Number": "RFI-1",
                    "Subject": "Support detail",
                    "Status": "Closed",
                    "Submitted Date": d(-10),
                    "Due Date": d(3),
                    "Response Date": "",
                    "Responsible Party": "Engineer of Record",
                    "Blocks Work": "No",
                    "Related Activities": "ACT-1",
                    "External Reference": "X-RFI-1",
                    "Revision": 0,
                    "Last Modified": ts(-1),
                }
            ],
        )
    ],
)
S(
    "S10",
    "Answered blocking RFI counts as responded (configured open statuses)",
    "false_positive",
    [_upd("rfis", 0, {"Status": "Answered"})],
    {"ACT-1": READY},
)

# ---- submittals
S(
    "S11",
    "Submittal under review",
    "submittal",
    [_upd("submittals", 0, {"Status": "Under Review", "Review Date": ""})],
    {"ACT-1": ("AT_RISK", ["SUBMITTAL_AWAITING_REVIEW"])},
)
S(
    "S12",
    "Rejected submittal",
    "submittal",
    [_upd("submittals", 0, {"Status": "Rejected"})],
    {"ACT-1": ("BLOCKED", ["SUBMITTAL_REJECTED"])},
    critical=True,
)
S(
    "S13",
    "Submittal returned revise and resubmit",
    "submittal",
    [_upd("submittals", 0, {"Status": "Revise and Resubmit"})],
    {"ACT-1": ("BLOCKED", ["SUBMITTAL_REVISE_RESUBMIT"])},
    critical=True,
)
S(
    "S14",
    "Required submittal missing",
    "missing",
    [_clear("submittals")],
    {"ACT-1": ("NEEDS_REVIEW", ["SUBMITTAL_REQUIRED_MISSING"])},
    critical=True,
)
S(
    "S15",
    "Approved-as-noted is not treated as approval by default",
    "submittal",
    [_upd("submittals", 0, {"Status": "Approved as Noted"})],
    {"ACT-1": ("NEEDS_REVIEW", ["SUBMITTAL_APPROVED_AS_NOTED"])},
    critical=True,
)
S(
    "S16",
    "Submitted with no reviewer",
    "submittal",
    [_upd("submittals", 0, {"Status": "Submitted", "Review Date": "", "Reviewer": ""})],
    {"ACT-1": ("NEEDS_REVIEW", ["SUBMITTAL_AWAITING_REVIEW", "SUBMITTAL_NO_REVIEWER"])},
)
S(
    "S17",
    "Pending submittal required after activity start",
    "submittal",
    [_upd("submittals", 0, {"Status": "Under Review", "Review Date": "", "Required Date": d(8)})],
    {"ACT-1": ("AT_RISK", ["SUBMITTAL_AWAITING_REVIEW", "SUBMITTAL_LATE_FOR_NEED_DATE"])},
)
S(
    "S18",
    "Unrecognised submittal status",
    "unknown",
    [_upd("submittals", 0, {"Status": "Pending clarification"})],
    {"ACT-1": ("NEEDS_REVIEW", ["SUBMITTAL_STATUS_UNKNOWN"])},
    critical=True,
)
S(
    "S19",
    "Material released against superseded submittal revision",
    "revision",
    [_upd("materials", 0, {"Submittal Rev": 0})],
    {"ACT-1": ("NEEDS_REVIEW", ["SUBMITTAL_REVISION_MISMATCH"])},
)

# ---- materials and deliveries
S(
    "S20",
    "Required material record missing",
    "missing",
    [_clear("materials", "deliveries")],
    {"ACT-1": ("NEEDS_REVIEW", ["MATERIAL_REQUIRED_MISSING"])},
    critical=True,
)
S(
    "S21",
    "Material with no delivery record",
    "material",
    [_clear("deliveries")],
    {"ACT-1": ("NEEDS_REVIEW", ["MATERIAL_NO_DELIVERY"])},
)
S(
    "S22",
    "Delivery expected after need date",
    "material",
    [_upd("deliveries", 0, {"Status": "In Transit", "Expected Date": d(7), "Actual Date": "", "Qty Received": 0})],
    {"ACT-1": ("AT_RISK", ["DELIVERY_LATE"])},
)
S(
    "S23",
    "Delivery expected exactly on need date (boundary)",
    "false_positive",
    [_upd("deliveries", 0, {"Status": "In Transit", "Expected Date": d(4), "Actual Date": "", "Qty Received": 0})],
    {"ACT-1": READY},
)
S(
    "S24",
    "Partial delivery",
    "material",
    [_upd("deliveries", 0, {"Status": "Partial", "Expected Date": d(3), "Qty Received": 6})],
    {"ACT-1": ("AT_RISK", ["DELIVERY_PARTIAL"])},
)
S(
    "S25",
    "Delivered quantity short",
    "material",
    [_upd("deliveries", 0, {"Qty Received": 7})],
    {"ACT-1": ("AT_RISK", ["DELIVERY_QUANTITY_SHORT"])},
)
S(
    "S26",
    "Unrecognised delivery status",
    "unknown",
    [_upd("deliveries", 0, {"Status": "Held at port", "Actual Date": "", "Expected Date": d(2)})],
    {"ACT-1": ("NEEDS_REVIEW", ["DELIVERY_STATUS_UNKNOWN"])},
    critical=True,
)
S(
    "S27",
    "Two delivery records for one shipment disagree on date",
    "conflict",
    [
        _upd("deliveries", 0, {"Status": "In Transit", "Expected Date": d(2), "Actual Date": "", "Qty Received": 0}),
        _add("deliveries", dl("DEL-2", "MAT-1", 3, None, "In Transit", 0, "ASN-1")),
    ],
    {"ACT-1": ("NEEDS_REVIEW", ["DELIVERY_DATE_CONFLICT"])},
)
S(
    "S28",
    "Delivery references unknown material",
    "orphan",
    [_add("deliveries", dl("DEL-2", "MAT-404", 2, None, "Scheduled", 0, "ASN-9"))],
    {"ACT-1": READY},
    project=["ORPHANED_RECORD", "REFERENCE_UNRESOLVED"],
)

# ---- inspections
S(
    "S29",
    "Required inspection missing",
    "missing",
    [_plumbing_with(None)],
    {"ACT-1": ("NEEDS_REVIEW", ["INSPECTION_REQUIRED_MISSING"])},
    critical=True,
)
S(
    "S30",
    "Inspection not scheduled",
    "inspection",
    [_plumbing_with(ins("Not Scheduled", None, None, ""))],
    {"ACT-1": ("AT_RISK", ["INSPECTION_NOT_SCHEDULED"])},
)
S(
    "S31",
    "Failed inspection",
    "inspection",
    [_plumbing_with(ins("Completed", -1, -1, "Fail"))],
    {"ACT-1": ("BLOCKED", ["INSPECTION_FAILED"])},
    critical=True,
)
S(
    "S32",
    "Inspection scheduled in the past, not completed",
    "inspection",
    [_plumbing_with(ins("Scheduled", -1, None, ""))],
    {"ACT-1": ("AT_RISK", ["INSPECTION_INCOMPLETE"])},
)
S(
    "S33",
    "Completed inspection with no result",
    "unknown",
    [_plumbing_with(ins("Completed", -1, -1, ""))],
    {"ACT-1": ("NEEDS_REVIEW", ["INSPECTION_RESULT_UNKNOWN"])},
    critical=True,
)
S("S34", "Passed inspection", "normal", [_plumbing_with(ins("Completed", -1, -1, "Pass"))], {"ACT-1": READY})

# ---- ownership
S(
    "S35",
    "Activity has no owner",
    "ownership",
    [_upd("activities", 0, {"Owner Email": ""})],
    {"ACT-1": ("NEEDS_REVIEW", ["OWNER_MISSING"])},
    critical=True,
)
S(
    "S36",
    "Owner reference cannot be resolved",
    "ownership",
    [_upd("activities", 0, {"Owner Email": "ghost@example.com"})],
    {"ACT-1": ("NEEDS_REVIEW", ["OWNER_UNRESOLVED"])},
)
S(
    "S37",
    "Trade partner missing",
    "ownership",
    [_upd("activities", 0, {"Company": ""})],
    {"ACT-1": ("NEEDS_REVIEW", ["TRADE_PARTNER_MISSING"])},
)
S(
    "S38",
    "Trade partner inactive",
    "ownership",
    [_upd("activities", 0, {"Company": "TP-X"})],
    {"ACT-1": ("NEEDS_REVIEW", ["TRADE_PARTNER_INACTIVE"])},
)

# ---- dependencies
S(
    "S39",
    "Predecessor behind schedule and incomplete",
    "dependency",
    [
        _add("activities", gc(start=-10, finish=-1, status="In Progress", a_start=-10)),
        _add("dependencies", {"Predecessor": "ACT-0", "Successor": "ACT-1", "Type": "FS"}),
    ],
    {"ACT-1": ("AT_RISK", ["PREDECESSOR_INCOMPLETE"]), "ACT-0": READY},
)
S(
    "S40",
    "Predecessor finishes after successor starts",
    "dependency",
    [
        _add("activities", gc(start=1, finish=7)),
        _add("dependencies", {"Predecessor": "ACT-0", "Successor": "ACT-1", "Type": "FS"}),
    ],
    {"ACT-1": ("NEEDS_REVIEW", ["PREDECESSOR_FINISH_AFTER_SUCCESSOR_START"]), "ACT-0": READY},
)
S(
    "S41",
    "Dependency references missing activity",
    "orphan",
    [_add("dependencies", {"Predecessor": "ACT-404", "Successor": "ACT-1", "Type": "FS"})],
    {"ACT-1": ("NEEDS_REVIEW", ["DEPENDENCY_MISSING_ACTIVITY"])},
)
S(
    "S42",
    "Dependency loop",
    "dependency",
    [
        _add("activities", gc(start=11, finish=12)),
        _add("dependencies", {"Predecessor": "ACT-1", "Successor": "ACT-0", "Type": "FS"}),
        _add("dependencies", {"Predecessor": "ACT-0", "Successor": "ACT-1", "Type": "FS"}),
    ],
    {
        "ACT-1": ("NEEDS_REVIEW", ["DEPENDENCY_LOOP", "PREDECESSOR_FINISH_AFTER_SUCCESSOR_START"]),
        "ACT-0": ("NEEDS_REVIEW", ["DEPENDENCY_LOOP"]),
    },
    critical=True,
)
S(
    "S43",
    "Successor started while predecessor incomplete",
    "dependency",
    [
        _upd("activities", 0, {"Status": "In Progress", "Start": d(-1), "Actual Start": d(-1)}),
        _add("activities", gc(start=-10, finish=-2, status="In Progress", a_start=-10)),
        _add("dependencies", {"Predecessor": "ACT-0", "Successor": "ACT-1", "Type": "FS"}),
    ],
    {"ACT-1": ("NEEDS_REVIEW", ["SUCCESSOR_STARTED_BEFORE_PREDECESSOR", "PREDECESSOR_INCOMPLETE"]), "ACT-0": READY},
)
S(
    "S44",
    "Predecessor classified BLOCKED",
    "dependency",
    [
        _add("activities", gc(start=1, finish=4)),
        _add("dependencies", {"Predecessor": "ACT-0", "Successor": "ACT-1", "Type": "FS"}),
        _add(
            "rfis",
            {
                "RFI Number": "RFI-2",
                "Subject": "Hold",
                "Status": "Open",
                "Due Date": d(3),
                "Responsible Party": "EOR",
                "Blocks Work": "Yes",
                "Related Activities": "ACT-0",
                "Revision": 0,
                "Last Modified": ts(-1),
            },
        ),
    ],
    {"ACT-1": ("AT_RISK", ["PREDECESSOR_BLOCKED"]), "ACT-0": ("BLOCKED", ["RFI_BLOCKING_OPEN"])},
    critical=True,
)
S(
    "S45",
    "Completed predecessor (false-positive guard)",
    "false_positive",
    [
        _add("activities", gc(start=-5, finish=-3, status="Complete", a_start=-5, a_finish=-3)),
        _add("dependencies", {"Predecessor": "ACT-0", "Successor": "ACT-1", "Type": "FS"}),
    ],
    {"ACT-1": READY, "ACT-0": (None, [])},
)

# ---- schedule
S(
    "S46",
    "Planned finish before planned start",
    "invalid_date",
    [_upd("activities", 0, {"Finish": d(3)})],
    {"ACT-1": ("NEEDS_REVIEW", ["SCHEDULE_FINISH_BEFORE_START"])},
    critical=True,
)
S(
    "S47",
    "Activity without planned start",
    "unknown",
    [_upd("activities", 0, {"Start": ""})],
    {"ACT-1": ("NEEDS_REVIEW", ["SCHEDULE_MISSING_START"])},
    critical=True,
)
S(
    "S48",
    "Planned start passed, still not started",
    "schedule",
    [_upd("activities", 0, {"Start": d(-2), "Finish": d(3)})],
    {"ACT-1": ("AT_RISK", ["SCHEDULE_PAST_NOT_STARTED"])},
)
S(
    "S49",
    "Activity with no work area",
    "schedule",
    [_upd("activities", 0, {"Area Code": ""})],
    {"ACT-1": ("NEEDS_REVIEW", ["SCHEDULE_MISSING_TRADE_OR_AREA"])},
)
S(
    "S50",
    "Activity references unknown work area",
    "orphan",
    [_upd("activities", 0, {"Area Code": "WA-99"})],
    {"ACT-1": ("NEEDS_REVIEW", ["REFERENCE_UNRESOLVED"])},
)
S(
    "S51",
    "Schedule constraint references nonexistent RFI",
    "orphan",
    [_upd("activities", 0, {"Constraint RFIs": "RFI-99"})],
    {"ACT-1": ("NEEDS_REVIEW", ["REFERENCE_UNRESOLVED"])},
)

# ---- data integrity
S(
    "S52",
    "Two materials share one external PO reference",
    "duplicate",
    [
        _add("materials", mat("MAT-2", "PO-1")),
        _add("deliveries", dl("DEL-2", "MAT-2", -1, -1, "Delivered", 10, "ASN-2")),
    ],
    {"ACT-1": ("NEEDS_REVIEW", ["DUPLICATE_EXTERNAL_ID"])},
)
S(
    "S53",
    "Delivery reference matches two competing materials",
    "conflict",
    [
        _add("materials", mat("MAT-2", "PO-1")),
        _add("deliveries", dl("DEL-2", "MAT-2", -1, -1, "Delivered", 10, "ASN-2")),
        _add("deliveries", dl("DEL-3", "PO-1", 2, None, "Scheduled", 0, "ASN-3")),
    ],
    {"ACT-1": ("NEEDS_REVIEW", ["DUPLICATE_EXTERNAL_ID", "AMBIGUOUS_REFERENCE"])},
    project=["ORPHANED_RECORD"],
    critical=True,
)
S(
    "S54",
    "Conflicting submittal versions with the same revision",
    "conflict",
    [],
    {"ACT-1": ("NEEDS_REVIEW", ["REVISION_CONFLICT"])},
    critical=True,
    extra_files=[("submittals", "DESIGN_REVIEW_PORTAL", "SUB_REJECTED_COPY")],
)
S(
    "S55",
    "Identical submittal revision received twice",
    "duplicate",
    [],
    {"ACT-1": ("READY", ["DUPLICATE_REVISION"])},
    extra_files=[("submittals", "DESIGN_REVIEW_PORTAL", "SUB_IDENTICAL_COPY")],
)
S(
    "S56",
    "Newer approved revision supersedes pending revision",
    "revision",
    [_upd("submittals", 0, {"Status": "Under Review", "Review Date": ""}), _upd("materials", 0, {"Submittal Rev": 2})],
    {"ACT-1": READY},
    extra_files=[("submittals", "SUBMITTAL_LOG", "SUB_REV2_APPROVED")],
)
S(
    "S57",
    "Older revision received after newer is not applied",
    "revision",
    [_upd("submittals", 0, {"Revision": 2}), _upd("materials", 0, {"Submittal Rev": 2})],
    {"ACT-1": READY},
    extra_files=[("submittals", "SUBMITTAL_LOG", "SUB_REV1_PENDING_OLD")],
)
S(
    "S58",
    "Higher revision carries an older timestamp",
    "timestamps",
    [_upd("rfis", 0, {"Revision": 1})],
    {"ACT-1": ("NEEDS_REVIEW", ["INCONSISTENT_SOURCE_TIMESTAMPS"])},
    extra_files=[("rfis", "FIELD_COORDINATION", "RFI_REV2_OLDER")],
)
S(
    "S59",
    "Source timestamp after the reference date",
    "timestamps",
    [_upd("deliveries", 0, {"Last Modified": ts(5)})],
    {"ACT-1": ("NEEDS_REVIEW", ["INCONSISTENT_SOURCE_TIMESTAMPS"])},
)
S(
    "S60",
    "Open RFI not updated for 45 days",
    "stale",
    [
        _upd(
            "rfis",
            0,
            {"Status": "Open", "Blocks Work": "No", "Due Date": d(3), "Response Date": "", "Last Modified": ts(-45)},
        )
    ],
    {"ACT-1": ("AT_RISK", ["STALE_RECORD"])},
)
S(
    "S61",
    "Closed RFI not updated for 45 days (false-positive guard)",
    "false_positive",
    [_upd("rfis", 0, {"Last Modified": ts(-45)})],
    {"ACT-1": READY},
)
S(
    "S62",
    "RFI due date before submitted date",
    "invalid_date",
    [_upd("rfis", 0, {"Submitted Date": d(-5), "Due Date": d(-12), "Response Date": ""})],
    {"ACT-1": ("NEEDS_REVIEW", ["INVALID_DATE_ORDER"])},
)
S(
    "S63",
    "No requirement profile for trade",
    "unknown",
    [_upd("activities", 0, {"Trade": "Elevator"})],
    {"ACT-1": ("NEEDS_REVIEW", ["REQUIREMENT_PROFILE_MISSING"])},
    critical=True,
)
S(
    "S64",
    "All supporting records absent; profile requires them",
    "missing",
    [_plumbing_with(None), _clear("submittals", "materials", "deliveries", "rfis")],
    {
        "ACT-1": (
            "NEEDS_REVIEW",
            ["SUBMITTAL_REQUIRED_MISSING", "MATERIAL_REQUIRED_MISSING", "INSPECTION_REQUIRED_MISSING"],
        )
    },
    critical=True,
)
S(
    "S65",
    "Explicit profile requiring no records",
    "normal",
    [
        _upd("activities", 0, {"Trade": "General Conditions", "Company": ""}),
        _clear("submittals", "materials", "deliveries", "rfis"),
    ],
    {"ACT-1": READY},
)
S(
    "S66",
    "Multiple simultaneous issues",
    "multiple",
    [
        _upd("rfis", 0, {"Status": "Open", "Due Date": d(3), "Response Date": ""}),
        _upd("submittals", 0, {"Status": "Rejected"}),
        _upd("activities", 0, {"Owner Email": ""}),
        _upd("deliveries", 0, {"Status": "In Transit", "Expected Date": d(9), "Actual Date": "", "Qty Received": 0}),
    ],
    {"ACT-1": ("BLOCKED", ["RFI_BLOCKING_OPEN", "SUBMITTAL_REJECTED", "OWNER_MISSING", "DELIVERY_LATE"])},
    critical=True,
)
S(
    "S67",
    "Submittal not related to any activity",
    "orphan",
    [
        _add(
            "submittals",
            {
                "Submittal Number": "SUB-2",
                "Title": "Unlinked",
                "Revision": 0,
                "Status": "Submitted",
                "Reviewer": "EOR",
                "Related Activities": "",
                "Last Modified": ts(-1),
            },
        )
    ],
    {"ACT-1": READY},
    project=["ORPHANED_RECORD"],
)
S(
    "S68",
    "Activity record without source provenance",
    "provenance",
    [],
    {"ACT-1": ("NEEDS_REVIEW", ["MISSING_PROVENANCE"])},
    critical=True,
    post_load="strip_activity_provenance",
)
S(
    "S69",
    "Completed activity is not assessed",
    "edge",
    [
        _upd(
            "activities",
            0,
            {"Status": "Complete", "Start": d(-10), "Finish": d(-5), "Actual Start": d(-10), "Actual Finish": d(-5)},
        ),
        _upd("submittals", 0, {"Status": "Rejected"}),
    ],
    {"ACT-1": (None, [])},
)
S(
    "S70",
    "Approved-as-noted with explicit configured interpretation APPROVED",
    "configuration",
    [_upd("submittals", 0, {"Status": "Approved as Noted"})],
    {"ACT-1": READY},
    rule_overrides={"SUBMITTAL_APPROVED_AS_NOTED": {"params": {"interpretation": "APPROVED"}}},
)
S(
    "S71",
    "Start-to-start tie is not evaluated as finish-to-start",
    "false_positive",
    [
        _add("activities", gc(start=1, finish=7)),
        _add("dependencies", {"Predecessor": "ACT-0", "Successor": "ACT-1", "Type": "SS"}),
    ],
    {"ACT-1": READY, "ACT-0": READY},
)


def named_extra(name: str, ds: dict) -> list[dict]:
    """Second-source files that are derived from the scenario's own baseline rows."""
    sub = copy.deepcopy(ds["submittals"][0]) if ds["submittals"] else {}
    rfi = copy.deepcopy(ds["rfis"][0]) if ds["rfis"] else {}
    if name == "SUB_REJECTED_COPY":
        return [{**sub, "Status": "Rejected", "Last Modified": ts(-1)}]
    if name == "SUB_IDENTICAL_COPY":
        return [{**sub, "Last Modified": ts(-1)}]
    if name == "SUB_REV2_APPROVED":
        return [{**sub, "Revision": 2, "Status": "Approved", "Review Date": d(-1), "Last Modified": ts(-1)}]
    if name == "SUB_REV1_PENDING_OLD":
        return [{**sub, "Revision": 1, "Status": "Under Review", "Review Date": "", "Last Modified": ts(-10)}]
    if name == "RFI_REV2_OLDER":
        return [{**rfi, "Revision": 2, "Last Modified": ts(-9)}]
    raise KeyError(name)


def build_dataset(scenario: dict) -> dict:
    ds = base()
    for m in scenario["mutations"]:
        m(ds)
    return ds


def export_json() -> list[dict]:
    """Serialisable view of every scenario (inputs and expectations) for documentation/review."""
    out = []
    for sc in SCENARIOS:
        ds = build_dataset(sc)
        extra = [
            {"record_type": rt, "source_system": sys, "rows": rows if isinstance(rows, list) else named_extra(rows, ds)}
            for rt, sys, rows in sc["extra_files"]
        ]
        out.append(
            {
                k: sc[k]
                for k in (
                    "id",
                    "name",
                    "category",
                    "critical",
                    "expected",
                    "project_findings",
                    "rule_overrides",
                    "post_load",
                )
            }
            | {"input": ds, "extra_files": extra}
        )
    return out
