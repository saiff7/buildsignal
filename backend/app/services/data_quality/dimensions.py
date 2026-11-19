"""Seven data-quality dimensions, each scored independently (no blended score).

For each dimension a record either passes or fails; the dimension score is passing / evaluated.
Every failure carries a reason so examples can be shown to users.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.services.readiness_engine.context import EngineContext
from app.services.readiness_engine.rules import _is_open, _revision_analysis

DIMENSIONS: dict[str, str] = {
    "completeness": "Fields needed to use the record operationally are populated (e.g. activity owner, trade "
    "partner, work area and dates; RFI due date and responsible party; submittal reviewer).",
    "validity": "Values conform to the domain: statuses are recognised (not UNKNOWN) and dates are in a "
    "possible order.",
    "consistency": "The record does not have conflicting versions, conflicting delivery dates or inconsistent "
    "source timestamps.",
    "uniqueness": "The record's external reference is not shared with another record of the same type and it "
    "was not received as duplicate copies.",
    "referential_integrity": "Every reference the record declares resolved to exactly one record, and supporting "
    "records are connected to at least one activity.",
    "timeliness": "Open records were updated in their source system within the staleness threshold.",
    "provenance": "The record links to a source file, row locator and payload hash.",
}

KINDS = [
    ("activity", "activities", "activity_code"),
    ("rfi", "rfis", "rfi_number"),
    ("submittal", "submittals", "submittal_number"),
    ("material", "materials", "material_code"),
    ("delivery", "deliveries", "delivery_code"),
    ("inspection", "inspections", "inspection_code"),
    ("trade_partner", "trade_partners", "external_reference"),
]

COMPLETENESS_FIELDS = {
    "rfis": ["submitted_date", "due_date", "responsible_party"],
    "submittals": ["specification_section", "required_date", "reviewer"],
    "materials": ["supplier", "quantity", "unit", "required_date"],
    "inspections": ["required_date", "scheduled_date", "inspector"],
    "trade_partners": ["company_name", "trade_type"],
}


def _collection(ctx: EngineContext, rtype: str) -> dict[int, Any]:
    return getattr(ctx, rtype)


def compute_dimensions(ctx: EngineContext) -> dict[str, Any]:
    stale_days = (
        int(ctx.configs["STALE_RECORD"].params.get("stale_after_days", 30)) if "STALE_RECORD" in ctx.configs else 30
    )
    rev = _revision_analysis(ctx)
    conflict_keys = {(c["record_type"], c["external_id"]) for c in rev["conflicts"]}
    dup_rev_keys = {(d["record_type"], d["external_id"]) for d in rev["duplicates"]}
    ts_bad: set[tuple[str, str]] = set()
    for key, versions in ctx.history.items():
        stamped = sorted([v for v in versions if v.source_timestamp], key=lambda v: (v.source_revision, v.id))
        if any(v.source_timestamp > ctx.end_of_reference_day for v in stamped):
            ts_bad.add(key)
        for i, lo in enumerate(stamped):
            for hi in stamped[i + 1 :]:
                if hi.source_revision > lo.source_revision and hi.source_timestamp < lo.source_timestamp:
                    ts_bad.add(key)
    unresolved_from = {(u.from_type, u.from_key) for u in ctx.unresolved}
    delivery_conflict: set[int] = set()
    groups: dict[tuple[int, str], set] = defaultdict(set)
    for d in ctx.deliveries.values():
        if d.material_id and d.delivery_reference and d.delivery_status not in ("DELIVERED", "CANCELLED"):
            groups[(d.material_id, d.delivery_reference)].add(d.expected_delivery_date)
    for d in ctx.deliveries.values():
        if d.material_id and d.delivery_reference and len(groups.get((d.material_id, d.delivery_reference), ())) > 1:
            delivery_conflict.add(d.id)
    ext_counts: dict[tuple[str, str], int] = defaultdict(int)
    for kind, rtype, _col in KINDS:
        attr = "external_schedule_id" if kind == "activity" else "external_reference"
        if kind in ("delivery", "inspection", "trade_partner"):
            continue
        for obj in _collection(ctx, rtype).values():
            v = getattr(obj, attr, None)
            if v:
                ext_counts[(kind, v)] += 1

    results: dict[str, dict[str, Any]] = {
        d: {
            "evaluated": 0,
            "passing": 0,
            "by_record_type": defaultdict(lambda: {"evaluated": 0, "passing": 0}),
            "examples": [],
        }
        for d in DIMENSIONS
    }

    def record(dim: str, rtype: str, label: str, ok: bool, reason: str = "") -> None:
        r = results[dim]
        r["evaluated"] += 1
        r["by_record_type"][rtype]["evaluated"] += 1
        if ok:
            r["passing"] += 1
            r["by_record_type"][rtype]["passing"] += 1
        elif len(r["examples"]) < 10:
            r["examples"].append({"record_type": rtype, "record": label, "reason": reason})

    for kind, rtype, col in KINDS:
        for obj in sorted(_collection(ctx, rtype).values(), key=lambda o: getattr(o, col)):
            label = getattr(obj, col)
            sr = ctx.source_records.get(obj.source_record_id) if obj.source_record_id else None
            hist_key = (rtype, label)

            # completeness
            if kind == "activity":
                missing = [f for f in ("trade_type", "planned_start", "planned_finish") if not getattr(obj, f)]
                for to_type, name in (
                    ("USER", "owner"),
                    ("TRADE_PARTNER", "trade partner"),
                    ("WORK_AREA", "work area"),
                ):
                    if not ctx.declared_for("activities", label, to_type):
                        missing.append(name)
            elif kind == "delivery":
                missing = []
                if obj.delivery_status == "DELIVERED":
                    if not obj.actual_delivery_date:
                        missing.append("actual_delivery_date")
                elif not obj.expected_delivery_date:
                    missing.append("expected_delivery_date")
                if obj.delivery_status in ("DELIVERED", "PARTIAL") and obj.quantity_received is None:
                    missing.append("quantity_received")
            else:
                missing = [f for f in COMPLETENESS_FIELDS[rtype] if getattr(obj, f) in (None, "")]
                if kind == "inspection" and obj.status in ("COMPLETED", "CANCELLED"):
                    missing = [m for m in missing if m != "scheduled_date"]
            record("completeness", rtype, label, not missing, "missing " + ", ".join(missing))

            # validity
            invalid = []
            for attr in ("status", "delivery_status", "result"):
                if getattr(obj, attr, None) == "UNKNOWN":
                    invalid.append(f"{attr} not recognised")
            pairs = {
                "activity": [("planned_start", "planned_finish"), ("actual_start", "actual_finish")],
                "rfi": [("submitted_date", "due_date"), ("submitted_date", "response_date")],
                "submittal": [("submitted_date", "review_date")],
            }.get(kind, [])
            for a_, b_ in pairs:
                av, bv = getattr(obj, a_), getattr(obj, b_)
                if av and bv and bv < av:
                    invalid.append(f"{b_} before {a_}")
            record("validity", rtype, label, not invalid, "; ".join(invalid))

            # consistency
            issues = []
            if hist_key in conflict_keys:
                issues.append("conflicting versions with the same revision")
            if hist_key in ts_bad:
                issues.append("inconsistent source timestamps")
            if kind == "delivery" and obj.id in delivery_conflict:
                issues.append("conflicting expected dates for the same shipment reference")
            record("consistency", rtype, label, not issues, "; ".join(issues))

            # uniqueness
            uniq = []
            ext_attr = "external_schedule_id" if kind == "activity" else "external_reference"
            ext = getattr(obj, ext_attr, None) if kind not in ("delivery", "inspection", "trade_partner") else None
            if ext and ext_counts[(kind, ext)] > 1:
                uniq.append(f"external reference '{ext}' shared by {ext_counts[(kind, ext)]} records")
            if hist_key in dup_rev_keys:
                uniq.append("duplicate copies of the same revision received")
            record("uniqueness", rtype, label, not uniq, "; ".join(uniq))

            # referential integrity
            ri = []
            if (rtype, label) in unresolved_from:
                ri.append("declares a reference that did not resolve")
            if kind in ("rfi", "submittal", "material", "inspection") and not ctx.activities_of(kind, obj.id, False):
                ri.append("not linked to any activity")
            if kind == "delivery" and obj.material_id is None:
                ri.append("not linked to a material")
            record("referential_integrity", rtype, label, not ri, "; ".join(ri))

            # timeliness
            if sr is not None:
                ts = sr.source_timestamp or sr.created_at
                age = (ctx.reference_date - ts.date()).days
                is_open = _is_open(kind, obj, ctx) if kind in ("rfi", "submittal", "delivery", "inspection") else False
                record(
                    "timeliness",
                    rtype,
                    label,
                    not (is_open and age > stale_days),
                    f"open and last updated {age} days before the reference date",
                )

            # provenance
            ok = sr is not None and bool(sr.payload_sha256) and sr.source_file is not None
            record("provenance", rtype, label, ok, "no source file / row / hash recorded")

    out = {}
    for dim, r in results.items():
        ev = r["evaluated"]
        out[dim] = {
            "dimension": dim,
            "definition": DIMENSIONS[dim],
            "evaluated": ev,
            "passing": r["passing"],
            "failing": ev - r["passing"],
            "pct": round(100.0 * r["passing"] / ev, 1) if ev else None,
            "by_record_type": {
                k: {
                    **v,
                    "failing": v["evaluated"] - v["passing"],
                    "pct": round(100.0 * v["passing"] / v["evaluated"], 1) if v["evaluated"] else None,
                }
                for k, v in sorted(r["by_record_type"].items())
            },
            "examples": r["examples"],
        }
    return out
