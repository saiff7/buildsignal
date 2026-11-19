"""Deterministic readiness rules.

Every rule is a pure function of the project snapshot (``EngineContext``) and its versioned
configuration. Rules are administrative *record* checks: they never assert anything about physical
jobsite conditions or safety.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import timedelta
from typing import Any

from app.models import Activity, RequirementProfile
from app.services.evidence.builder import EvidenceSpec, config_evidence, field_evidence, record_evidence
from app.services.readiness_engine.catalog import Detection, rule
from app.services.readiness_engine.context import EngineContext, RuleConfig

# ----------------------------------------------------------------------------------------- helpers


def _d(
    code: str,
    aid: int | None,
    subject: str,
    title: str,
    desc: str,
    ev: list[EvidenceSpec],
    inputs: list[str],
    confidence: float = 1.0,
) -> Detection:
    return Detection(code, aid, subject, title, desc, ev, inputs, confidence)


def link_evidence(ctx: EngineContext, link: Any, label: str) -> list[EvidenceSpec]:
    sr = ctx.source_records.get(link.source_record_id) if link.source_record_id else None
    if sr is None:
        return []
    m = re.search(r"'([^']*)'$", link.relationship_source or "")
    header = m.group(1) if m else None
    raw = ctx.raw_payload(sr)
    return [
        EvidenceSpec(
            "RELATIONSHIP",
            sr.id,
            header,
            raw.get(header, "") if header else None,
            f"{label} linked via {link.relationship_source} — {link.match_method}, confidence {link.confidence:.2f}",
            sr.payload_sha256,
        )
    ]


def profile_for(ctx: EngineContext, a: Activity) -> RequirementProfile | None:
    return ctx.profiles.get(a.trade_type) if a.trade_type else None


def _req(ctx: EngineContext, a: Activity, attr: str) -> bool:
    """Base requirements default to True when no profile exists (fail closed)."""
    p = profile_for(ctx, a)
    return True if p is None else bool(getattr(p, attr))


def _profile_ref(p: RequirementProfile) -> str:
    return f"Requirement profile '{p.trade_type}' v{p.version} (project configuration)"


def _acts(ctx: EngineContext):
    for aid in sorted(ctx.assessable_ids()):
        yield ctx.activities[aid]


def _aan_counts_as_approved(ctx: EngineContext) -> bool:
    cfg = ctx.configs.get("SUBMITTAL_APPROVED_AS_NOTED")
    return bool(cfg and cfg.params.get("interpretation") == "APPROVED")


# ---------------------------------------------------------------------------------------------- RFI


@rule(
    "RFI_BLOCKING_OPEN",
    "RFI",
    "Blocking RFI is still open",
    "A linked RFI is explicitly marked as blocking work and its status is still open.",
    "CRITICAL",
    "BLOCKING",
    params={"open_statuses": ["OPEN"]},
    locked=True,
)
def rfi_blocking_open(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("rfi", a.id):
            r = ctx.rfis[link.rfi_id]
            if r.blocks_work and r.status in cfg.params["open_statuses"]:
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"rfi:{r.id}",
                        f"{r.rfi_number} is open and marked as blocking work",
                        f"{r.rfi_number} ('{r.subject}') has status {r.status} and is explicitly flagged as "
                        f"blocking work. {a.activity_code} cannot be considered administratively clear until "
                        "the RFI is answered or closed in the source RFI log.",
                        field_evidence(ctx, r, ["status", "blocks_work"]) + link_evidence(ctx, link, r.rfi_number),
                        [f"activity:{a.id}", f"rfi:{r.id}"],
                        link.confidence,
                    )
                )
    return out


@rule(
    "RFI_OVERDUE",
    "RFI",
    "RFI response is overdue",
    "A linked open RFI has a due date earlier than the reference date.",
    "HIGH",
    "WARNING",
    params={"open_statuses": ["OPEN"], "grace_days": 0},
)
def rfi_overdue(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    grace = int(cfg.params.get("grace_days", 0))
    for a in _acts(ctx):
        for link in ctx.linked("rfi", a.id):
            r = ctx.rfis[link.rfi_id]
            if (
                r.status in cfg.params["open_statuses"]
                and r.due_date
                and r.due_date + timedelta(days=grace) < ctx.reference_date
            ):
                days = (ctx.reference_date - r.due_date).days
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"rfi:{r.id}",
                        f"{r.rfi_number} response is {days} day(s) overdue",
                        f"{r.rfi_number} was due {r.due_date.isoformat()} and is still {r.status} as of the "
                        f"reference date {ctx.reference_date.isoformat()}.",
                        field_evidence(ctx, r, ["status", "due_date"]) + link_evidence(ctx, link, r.rfi_number),
                        [f"activity:{a.id}", f"rfi:{r.id}"],
                        link.confidence,
                    )
                )
    return out


@rule(
    "RFI_NO_RESPONSIBLE_PARTY",
    "RFI",
    "Open RFI has no responsible party",
    "A linked open RFI does not name a responsible party (ball-in-court).",
    "MEDIUM",
    "REVIEW",
    params={"open_statuses": ["OPEN"]},
)
def rfi_no_responsible(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("rfi", a.id):
            r = ctx.rfis[link.rfi_id]
            if r.status in cfg.params["open_statuses"] and not (r.responsible_party or "").strip():
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"rfi:{r.id}",
                        f"{r.rfi_number} has no responsible party",
                        f"{r.rfi_number} is open but no responsible party is recorded, so nobody is "
                        "accountable for the response.",
                        field_evidence(ctx, r, ["responsible_party", "status"])
                        + link_evidence(ctx, link, r.rfi_number),
                        [f"activity:{a.id}", f"rfi:{r.id}"],
                    )
                )
    return out


@rule(
    "RFI_NO_LINKED_ACTIVITY",
    "RFI",
    "RFI is not linked to any activity",
    "An RFI has no valid relationship to any schedule activity.",
    "MEDIUM",
    "INFORMATIONAL",
    scope="project",
)
def rfi_no_linked(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for r in sorted(ctx.rfis.values(), key=lambda x: x.rfi_number):
        if not ctx.activities_of("rfi", r.id, assessable_only=False):
            out.append(
                _d(
                    cfg.code,
                    None,
                    f"rfi:{r.id}",
                    f"{r.rfi_number} is not linked to a valid activity",
                    f"{r.rfi_number} ('{r.subject}') could not be connected to any schedule activity. Its "
                    "impact on upcoming work cannot be evaluated until the relationship is corrected.",
                    field_evidence(ctx, r, ["rfi_number", "related_activities", "status"]),
                    [f"rfi:{r.id}"],
                )
            )
    return out


# ------------------------------------------------------------------------------------ revision analysis


def _canonical_for(ctx: EngineContext, record_type: str, external_id: str) -> tuple[str, Any] | None:
    finders = {
        "activities": ("activity", ctx.activities, "activity_code"),
        "rfis": ("rfi", ctx.rfis, "rfi_number"),
        "submittals": ("submittal", ctx.submittals, "submittal_number"),
        "materials": ("material", ctx.materials, "material_code"),
        "deliveries": ("delivery", ctx.deliveries, "delivery_code"),
        "inspections": ("inspection", ctx.inspections, "inspection_code"),
        "trade_partners": ("trade_partner", ctx.trade_partners, "external_reference"),
    }
    if record_type not in finders:
        return None
    kind, coll, col = finders[record_type]
    for obj in coll.values():
        if getattr(obj, col) == external_id:
            return kind, obj
    return None


def record_targets(ctx: EngineContext, record_type: str, external_id: str) -> list[int | None]:
    if record_type == "dependencies":
        succ_code = external_id.split("->")[-1]
        for a in ctx.activities.values():
            if a.activity_code == succ_code:
                return [a.id] if ctx.is_assessable(a) else [None]
        return [None]
    found = _canonical_for(ctx, record_type, external_id)
    if not found:
        return [None]
    kind, obj = found
    if kind == "trade_partner":
        ids = sorted(a.id for a in ctx.activities.values() if a.trade_partner_id == obj.id and ctx.is_assessable(a))
        return list(ids) or [None]
    t = ctx.targets(kind, obj.id)
    return t or [None]


def _revision_analysis(ctx: EngineContext) -> dict[str, list[dict]]:
    cache = getattr(ctx, "_rev_cache", None)
    if cache is not None:
        return cache
    conflicts: list[dict] = []
    duplicates: list[dict] = []
    for (rtype, ext_id), versions in sorted(ctx.history.items()):
        by_rev: dict[int, list] = defaultdict(list)
        for sr in versions:
            by_rev[sr.source_revision].append(sr)
        for rev, srs in sorted(by_rev.items()):
            hashes: dict[str, list] = defaultdict(list)
            for sr in srs:
                hashes[sr.payload_sha256].append(sr)
            if len(hashes) > 1:
                payloads = [json.loads(s.normalized_payload_json) for s in srs]
                keys = sorted({k for p in payloads for k in p if k not in ("source_revision", "source_timestamp")})
                differing = [
                    k for k in keys if len({json.dumps(p.get(k), sort_keys=True, default=str) for p in payloads}) > 1
                ]
                conflicts.append(
                    {
                        "record_type": rtype,
                        "external_id": ext_id,
                        "revision": rev,
                        "versions": srs,
                        "differing": differing,
                    }
                )
            for _h, same in hashes.items():
                files = {s.source_file_id for s in same}
                if len(same) > 1 and len(files) > 1:
                    duplicates.append({"record_type": rtype, "external_id": ext_id, "revision": rev, "versions": same})
    cache = {"conflicts": conflicts, "duplicates": duplicates}
    ctx._rev_cache = cache  # type: ignore[attr-defined]
    return cache


@rule(
    "RFI_STATUS_CONFLICT",
    "RFI",
    "Conflicting RFI status across sources",
    "Two imported versions of the same RFI with the same revision report different statuses.",
    "HIGH",
    "REVIEW",
    locked=True,
    scope="record",
)
def rfi_status_conflict(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for c in _revision_analysis(ctx)["conflicts"]:
        if c["record_type"] != "rfis" or "status" not in c["differing"]:
            continue
        ev = [e for sr in c["versions"] for e in record_evidence(ctx, sr.id, ["status"], "reported status")]
        statuses = sorted({json.loads(sr.normalized_payload_json).get("status") or "" for sr in c["versions"]})
        for aid in record_targets(ctx, "rfis", c["external_id"]):
            out.append(
                _d(
                    cfg.code,
                    aid,
                    f"rfi:{c['external_id']}:rev{c['revision']}",
                    f"{c['external_id']} has conflicting statuses ({' vs '.join(statuses)})",
                    f"Revision {c['revision']} of {c['external_id']} was received from more than one source "
                    f"with different statuses ({', '.join(statuses)}). No resolution rule establishes which "
                    "is authoritative, so the first applied version is retained and the conflict requires "
                    "human review.",
                    ev,
                    [f"source_record:{sr.id}" for sr in c["versions"]],
                )
            )
    return out


# -------------------------------------------------------------------------------------- submittals


@rule(
    "SUBMITTAL_REQUIRED_MISSING",
    "SUBMITTAL",
    "Required submittal is missing",
    "The activity's requirement profile requires a submittal but none is linked.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def submittal_required_missing(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        p = profile_for(ctx, a)
        if p and p.requires_submittal and not ctx.linked("submittal", a.id):
            out.append(
                _d(
                    cfg.code,
                    a.id,
                    "submittal:none",
                    f"No submittal linked to {a.activity_code}",
                    f"Trade {a.trade_type} requires an approved submittal, but no submittal record references "
                    f"{a.activity_code}. Missing records are never treated as satisfied.",
                    field_evidence(ctx, a, ["activity_code", "trade_type"], evidence_type="ABSENCE")
                    + [config_evidence(_profile_ref(p) + ": requires_submittal = true")],
                    [f"activity:{a.id}"],
                )
            )
    return out


def _submittal_status_rules(ctx: EngineContext, cfg: RuleConfig, statuses: set[str], title: str, desc: str):
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("submittal", a.id):
            s = ctx.submittals[link.submittal_id]
            if s.status in statuses:
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"submittal:{s.id}",
                        title.format(s=s),
                        desc.format(s=s, a=a),
                        field_evidence(ctx, s, ["status", "revision"]) + link_evidence(ctx, link, s.submittal_number),
                        [f"activity:{a.id}", f"submittal:{s.id}"],
                        link.confidence,
                    )
                )
    return out


@rule(
    "SUBMITTAL_AWAITING_REVIEW",
    "SUBMITTAL",
    "Required submittal awaiting review",
    "A linked submittal has not yet been returned with an approval.",
    "HIGH",
    "WARNING",
    params={"pending_statuses": ["NOT_SUBMITTED", "SUBMITTED", "UNDER_REVIEW"]},
)
def submittal_awaiting(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    return _submittal_status_rules(
        ctx,
        cfg,
        set(cfg.params["pending_statuses"]),
        "{s.submittal_number} rev {s.revision} is awaiting review",
        "{s.submittal_number} ('{s.title}') revision {s.revision} has status {s.status}; the configured approval "
        "has not been recorded for {a.activity_code}.",
    )


@rule(
    "SUBMITTAL_REJECTED",
    "SUBMITTAL",
    "Submittal rejected",
    "A linked submittal was returned as rejected.",
    "CRITICAL",
    "BLOCKING",
    locked=True,
)
def submittal_rejected(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    return _submittal_status_rules(
        ctx,
        cfg,
        {"REJECTED"},
        "{s.submittal_number} rev {s.revision} was rejected",
        "{s.submittal_number} ('{s.title}') revision {s.revision} is REJECTED. A compliant resubmission and "
        "approval must be recorded before {a.activity_code} is administratively clear.",
    )


@rule(
    "SUBMITTAL_REVISE_RESUBMIT",
    "SUBMITTAL",
    "Submittal returned for revision",
    "A linked submittal was returned 'revise and resubmit'.",
    "HIGH",
    "BLOCKING",
    locked=True,
)
def submittal_revise(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    return _submittal_status_rules(
        ctx,
        cfg,
        {"REVISE_RESUBMIT"},
        "{s.submittal_number} rev {s.revision} returned for revision",
        "{s.submittal_number} ('{s.title}') revision {s.revision} was returned REVISE_RESUBMIT; no approved "
        "revision is recorded for {a.activity_code}.",
    )


@rule(
    "SUBMITTAL_APPROVED_AS_NOTED",
    "SUBMITTAL",
    "Submittal approved as noted needs interpretation",
    "'Approved as noted' is not treated as an ordinary approval unless configuration explicitly says so.",
    "MEDIUM",
    "REVIEW",
    params={"interpretation": "REVIEW"},
    param_choices={"interpretation": ["REVIEW", "APPROVED"]},
)
def submittal_aan(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    if cfg.params.get("interpretation") == "APPROVED":
        return []
    return _submittal_status_rules(
        ctx,
        cfg,
        {"APPROVED_AS_NOTED"},
        "{s.submittal_number} is 'approved as noted' — notes need review",
        "{s.submittal_number} ('{s.title}') was returned APPROVED_AS_NOTED. Under the current configuration this "
        "is not an unconditional approval: someone must confirm the reviewer's notes are incorporated before "
        "{a.activity_code} is treated as administratively clear.",
    )


@rule(
    "SUBMITTAL_STATUS_UNKNOWN",
    "SUBMITTAL",
    "Submittal status not recognised",
    "A linked submittal has a status outside the configured vocabulary.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def submittal_unknown(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    return _submittal_status_rules(
        ctx,
        cfg,
        {"UNKNOWN"},
        "{s.submittal_number} has an unrecognised status",
        "The source status of {s.submittal_number} could not be mapped to a known review outcome. It is treated "
        "as unverified (never as approved) until the source record is corrected.",
    )


@rule(
    "SUBMITTAL_NO_REVIEWER",
    "SUBMITTAL",
    "Pending submittal has no reviewer",
    "A linked submittal awaiting review does not name a responsible reviewer.",
    "MEDIUM",
    "REVIEW",
)
def submittal_no_reviewer(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    pending = set(ctx.configs["SUBMITTAL_AWAITING_REVIEW"].params.get("pending_statuses", []))
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("submittal", a.id):
            s = ctx.submittals[link.submittal_id]
            if s.status in pending and not (s.reviewer or "").strip():
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"submittal:{s.id}",
                        f"{s.submittal_number} has no responsible reviewer",
                        f"{s.submittal_number} is {s.status} but no reviewer is recorded.",
                        field_evidence(ctx, s, ["reviewer", "status"]) + link_evidence(ctx, link, s.submittal_number),
                        [f"activity:{a.id}", f"submittal:{s.id}"],
                    )
                )
    return out


@rule(
    "SUBMITTAL_LATE_FOR_NEED_DATE",
    "SUBMITTAL",
    "Submittal approval date is after the activity need date",
    "A pending submittal's required approval date falls after the activity's planned start (less lead time).",
    "MEDIUM",
    "WARNING",
    params={"review_lead_days": 0},
)
def submittal_late(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    pending = set(ctx.configs["SUBMITTAL_AWAITING_REVIEW"].params.get("pending_statuses", []))
    lead = int(cfg.params.get("review_lead_days", 0))
    out = []
    for a in _acts(ctx):
        if not a.planned_start:
            continue
        need = a.planned_start - timedelta(days=lead)
        for link in ctx.linked("submittal", a.id):
            s = ctx.submittals[link.submittal_id]
            if s.status in pending and s.required_date and s.required_date > need:
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"submittal:{s.id}",
                        f"{s.submittal_number} approval date is after {a.activity_code} need date",
                        f"{s.submittal_number} is required by {s.required_date.isoformat()}, after the need date "
                        f"{need.isoformat()} derived from {a.activity_code} planned start "
                        f"{a.planned_start.isoformat()} less {lead} lead day(s).",
                        field_evidence(ctx, s, ["required_date", "status"]) + field_evidence(ctx, a, ["planned_start"]),
                        [f"activity:{a.id}", f"submittal:{s.id}"],
                    )
                )
    return out


@rule(
    "SUBMITTAL_REVISION_MISMATCH",
    "SUBMITTAL",
    "Material released against a different submittal revision",
    "A linked material order references a submittal revision that differs from the current submittal revision.",
    "MEDIUM",
    "REVIEW",
)
def submittal_revision_mismatch(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    by_number = {s.submittal_number: s for s in ctx.submittals.values()}
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("material", a.id):
            m = ctx.materials[link.material_id]
            s = by_number.get(m.submittal_number or "")
            if s and m.submittal_revision is not None and m.submittal_revision != s.revision:
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"material:{m.id}:submittal:{s.id}",
                        f"{m.material_code} released against {s.submittal_number} rev {m.submittal_revision}; "
                        f"current revision is {s.revision}",
                        f"The procurement record for {m.material_code} references {s.submittal_number} revision "
                        f"{m.submittal_revision}, but the submittal log's current revision is {s.revision} "
                        f"({s.status}). The order may not reflect the current reviewed design.",
                        field_evidence(ctx, m, ["submittal_number", "submittal_revision"])
                        + field_evidence(ctx, s, ["revision", "status"]),
                        [f"activity:{a.id}", f"material:{m.id}", f"submittal:{s.id}"],
                    )
                )
    return out


# --------------------------------------------------------------------------------------- materials


@rule(
    "MATERIAL_REQUIRED_MISSING",
    "MATERIAL",
    "Required material record missing",
    "The activity's requirement profile requires material records but none are linked.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def material_required_missing(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        p = profile_for(ctx, a)
        if p and p.requires_material and not ctx.linked("material", a.id):
            out.append(
                _d(
                    cfg.code,
                    a.id,
                    "material:none",
                    f"No material record linked to {a.activity_code}",
                    f"Trade {a.trade_type} requires material records, but no material order references "
                    f"{a.activity_code}.",
                    field_evidence(ctx, a, ["activity_code", "trade_type"], evidence_type="ABSENCE")
                    + [config_evidence(_profile_ref(p) + ": requires_material = true")],
                    [f"activity:{a.id}"],
                )
            )
    return out


def _active_deliveries(ctx: EngineContext, material_id: int):
    return [d for d in ctx.deliveries_by_material.get(material_id, []) if d.delivery_status != "CANCELLED"]


@rule(
    "MATERIAL_NO_DELIVERY",
    "MATERIAL",
    "No delivery record for required material",
    "A linked material has no (non-cancelled) delivery record.",
    "HIGH",
    "REVIEW",
)
def material_no_delivery(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("material", a.id):
            m = ctx.materials[link.material_id]
            if not _active_deliveries(ctx, m.id):
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"material:{m.id}",
                        f"{m.material_code} has no delivery record",
                        f"No delivery record is connected to {m.material_code} ('{m.description}'), so its "
                        "arrival cannot be verified from the logistics data.",
                        field_evidence(ctx, m, ["material_code", "required_date"])
                        + link_evidence(ctx, link, m.material_code),
                        [f"activity:{a.id}", f"material:{m.id}"],
                    )
                )
    return out


def _need_by(a: Activity, m) -> Any:
    dates = [d for d in (m.required_date, a.planned_start) if d]
    return min(dates) if dates else None


@rule(
    "DELIVERY_LATE",
    "MATERIAL",
    "Expected delivery is after the need date",
    "An undelivered shipment is expected after the material's required-on-site date or the activity start.",
    "HIGH",
    "WARNING",
    params={"buffer_days": 0},
)
def delivery_late(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    buffer = int(cfg.params.get("buffer_days", 0))
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("material", a.id):
            m = ctx.materials[link.material_id]
            need = _need_by(a, m)
            if need is None:
                continue
            for d in _active_deliveries(ctx, m.id):
                if (
                    d.delivery_status in ("SCHEDULED", "IN_TRANSIT", "PARTIAL")
                    and d.expected_delivery_date
                    and d.expected_delivery_date > need - timedelta(days=buffer)
                ):
                    days = (d.expected_delivery_date - need).days
                    out.append(
                        _d(
                            cfg.code,
                            a.id,
                            f"delivery:{d.id}",
                            f"{d.delivery_code} expected {days} day(s) after {m.material_code} need date",
                            f"{d.delivery_code} for {m.material_code} is expected "
                            f"{d.expected_delivery_date.isoformat()}, "
                            f"later than the need date {need.isoformat()} (earliest of the material's "
                            f"required-on-site date and {a.activity_code} planned start).",
                            field_evidence(ctx, d, ["expected_delivery_date", "delivery_status"])
                            + field_evidence(ctx, m, ["required_date"])
                            + field_evidence(ctx, a, ["planned_start"]),
                            [f"activity:{a.id}", f"material:{m.id}", f"delivery:{d.id}"],
                        )
                    )
    return out


@rule(
    "DELIVERY_PARTIAL",
    "MATERIAL",
    "Partial delivery",
    "A delivery for a linked material is recorded as partial.",
    "MEDIUM",
    "WARNING",
)
def delivery_partial(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("material", a.id):
            m = ctx.materials[link.material_id]
            for d in _active_deliveries(ctx, m.id):
                if d.delivery_status == "PARTIAL":
                    out.append(
                        _d(
                            cfg.code,
                            a.id,
                            f"delivery:{d.id}",
                            f"{d.delivery_code} is a partial delivery",
                            f"{d.delivery_code} for {m.material_code} is PARTIAL: {d.quantity_received or 0:g} "
                            f"of {m.quantity or 0:g} {m.unit or ''} received.".replace("  ", " "),
                            field_evidence(ctx, d, ["delivery_status", "quantity_received"])
                            + field_evidence(ctx, m, ["quantity"]),
                            [f"activity:{a.id}", f"material:{m.id}", f"delivery:{d.id}"],
                        )
                    )
    return out


@rule(
    "DELIVERY_STATUS_UNKNOWN",
    "MATERIAL",
    "Delivery status unknown",
    "A delivery's status is unrecognised, or an undelivered shipment has no expected date.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def delivery_unknown(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("material", a.id):
            m = ctx.materials[link.material_id]
            for d in _active_deliveries(ctx, m.id):
                no_eta = d.delivery_status in ("SCHEDULED", "IN_TRANSIT", "PARTIAL") and not d.expected_delivery_date
                if d.delivery_status == "UNKNOWN" or no_eta:
                    why = "has an unrecognised status" if d.delivery_status == "UNKNOWN" else "has no expected date"
                    out.append(
                        _d(
                            cfg.code,
                            a.id,
                            f"delivery:{d.id}",
                            f"{d.delivery_code} {why}",
                            f"{d.delivery_code} for {m.material_code} {why}; arrival timing cannot be verified.",
                            field_evidence(ctx, d, ["delivery_status", "expected_delivery_date"]),
                            [f"activity:{a.id}", f"material:{m.id}", f"delivery:{d.id}"],
                        )
                    )
    return out


@rule(
    "DELIVERY_QUANTITY_SHORT",
    "MATERIAL",
    "Delivered quantity less than ordered",
    "All deliveries are complete but the quantity received is below the ordered quantity.",
    "MEDIUM",
    "WARNING",
)
def delivery_short(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("material", a.id):
            m = ctx.materials[link.material_id]
            dels = _active_deliveries(ctx, m.id)
            if not dels or m.quantity is None or any(d.delivery_status != "DELIVERED" for d in dels):
                continue
            received = sum(d.quantity_received or 0 for d in dels)
            if received < m.quantity:
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"material:{m.id}",
                        f"{m.material_code} short: {received:g} of {m.quantity:g} {m.unit or ''} received".strip(),
                        f"Every delivery for {m.material_code} is marked DELIVERED, but only {received:g} of "
                        f"{m.quantity:g} {m.unit or ''} were received.",
                        field_evidence(ctx, m, ["quantity"])
                        + [e for d in dels for e in field_evidence(ctx, d, ["quantity_received", "delivery_status"])],
                        [f"activity:{a.id}", f"material:{m.id}"] + [f"delivery:{d.id}" for d in dels],
                    )
                )
    return out


@rule(
    "DELIVERY_DATE_CONFLICT",
    "MATERIAL",
    "Conflicting delivery dates",
    "Delivery records sharing a shipment reference report different expected dates.",
    "HIGH",
    "REVIEW",
)
def delivery_conflict(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for link in ctx.linked("material", a.id):
            m = ctx.materials[link.material_id]
            groups: dict[str, list] = defaultdict(list)
            for d in _active_deliveries(ctx, m.id):
                if d.delivery_reference and d.delivery_status != "DELIVERED":
                    groups[d.delivery_reference].append(d)
            for ref, dels in sorted(groups.items()):
                dates = sorted({d.expected_delivery_date for d in dels if d.expected_delivery_date})
                if len(dates) > 1:
                    out.append(
                        _d(
                            cfg.code,
                            a.id,
                            f"material:{m.id}:ref:{ref}",
                            f"Shipment {ref} has {len(dates)} different expected dates",
                            f"Delivery records {', '.join(d.delivery_code for d in dels)} share shipment "
                            f"reference {ref} for {m.material_code} but report different expected dates "
                            f"({', '.join(x.isoformat() for x in dates)}). No resolution rule selects one.",
                            [
                                e
                                for d in dels
                                for e in field_evidence(ctx, d, ["delivery_reference", "expected_delivery_date"])
                            ],
                            [f"activity:{a.id}", f"material:{m.id}"] + [f"delivery:{d.id}" for d in dels],
                        )
                    )
    return out


# ------------------------------------------------------------------------------------- inspections


@rule(
    "INSPECTION_REQUIRED_MISSING",
    "INSPECTION",
    "Required inspection missing",
    "The activity's requirement profile requires an inspection but none is linked.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def inspection_required_missing(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        p = profile_for(ctx, a)
        if p and p.requires_inspection and not ctx.linked("inspection", a.id):
            out.append(
                _d(
                    cfg.code,
                    a.id,
                    "inspection:none",
                    f"No inspection linked to {a.activity_code}",
                    f"Trade {a.trade_type} requires an inspection record, but none references {a.activity_code}.",
                    field_evidence(ctx, a, ["activity_code", "trade_type"], evidence_type="ABSENCE")
                    + [config_evidence(_profile_ref(p) + ": requires_inspection = true")],
                    [f"activity:{a.id}"],
                )
            )
    return out


def _inspections(ctx: EngineContext, a: Activity):
    for link in ctx.linked("inspection", a.id):
        i = ctx.inspections[link.inspection_id]
        if i.status != "CANCELLED":
            yield link, i


@rule(
    "INSPECTION_NOT_SCHEDULED",
    "INSPECTION",
    "Inspection not scheduled",
    "A linked inspection that is not complete has no scheduled date.",
    "HIGH",
    "WARNING",
)
def inspection_not_scheduled(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for _link, i in _inspections(ctx, a):
            if i.status != "COMPLETED" and (i.status == "NOT_SCHEDULED" or not i.scheduled_date):
                need = f" It is required by {i.required_date.isoformat()}." if i.required_date else ""
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"inspection:{i.id}",
                        f"{i.inspection_code} is not scheduled",
                        f"{i.inspection_code} ({i.inspection_type}) has status {i.status} and no scheduled date.{need}",
                        field_evidence(ctx, i, ["status", "scheduled_date", "required_date"]),
                        [f"activity:{a.id}", f"inspection:{i.id}"],
                    )
                )
    return out


@rule(
    "INSPECTION_FAILED",
    "INSPECTION",
    "Inspection failed",
    "A linked inspection result is FAIL.",
    "CRITICAL",
    "BLOCKING",
    locked=True,
)
def inspection_failed(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for _link, i in _inspections(ctx, a):
            if i.result == "FAIL":
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"inspection:{i.id}",
                        f"{i.inspection_code} failed",
                        f"{i.inspection_code} ({i.inspection_type}) is recorded with result FAIL"
                        + (f" on {i.completed_date.isoformat()}" if i.completed_date else "")
                        + ". A passing re-inspection must be recorded.",
                        field_evidence(ctx, i, ["result", "status", "completed_date"]),
                        [f"activity:{a.id}", f"inspection:{i.id}"],
                    )
                )
    return out


@rule(
    "INSPECTION_INCOMPLETE",
    "INSPECTION",
    "Inspection incomplete",
    "A linked inspection is incomplete, partially passed, or its scheduled date has passed without completion.",
    "MEDIUM",
    "WARNING",
)
def inspection_incomplete(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for _link, i in _inspections(ctx, a):
            overdue = i.status == "SCHEDULED" and i.scheduled_date and i.scheduled_date < ctx.reference_date
            if i.status == "INCOMPLETE" or i.result == "PARTIAL" or overdue:
                why = (
                    "scheduled date has passed without a recorded completion"
                    if overdue
                    else "is recorded as incomplete / partial"
                )
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"inspection:{i.id}",
                        f"{i.inspection_code} is incomplete",
                        f"{i.inspection_code} ({i.inspection_type}) {why}.",
                        field_evidence(ctx, i, ["status", "result", "scheduled_date"]),
                        [f"activity:{a.id}", f"inspection:{i.id}"],
                    )
                )
    return out


@rule(
    "INSPECTION_RESULT_UNKNOWN",
    "INSPECTION",
    "Inspection result unknown",
    "A linked inspection is complete but its result is missing or unrecognised.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def inspection_unknown(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        for _link, i in _inspections(ctx, a):
            if i.result == "UNKNOWN" or (i.status == "COMPLETED" and not i.result):
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"inspection:{i.id}",
                        f"{i.inspection_code} result is unknown",
                        f"{i.inspection_code} is {i.status} but the result is missing or not recognised; it "
                        "is not treated as passed.",
                        field_evidence(ctx, i, ["status", "result"]),
                        [f"activity:{a.id}", f"inspection:{i.id}"],
                    )
                )
    return out


# ---------------------------------------------------------------------------------------- ownership


@rule(
    "OWNER_MISSING",
    "OWNERSHIP",
    "Activity has no responsible owner",
    "No responsible owner is supplied for the activity.",
    "HIGH",
    "REVIEW",
)
def owner_missing(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        if _req(ctx, a, "requires_owner") and not ctx.declared_for("activities", a.activity_code, "USER"):
            out.append(
                _d(
                    cfg.code,
                    a.id,
                    "owner",
                    f"{a.activity_code} has no assigned owner",
                    f"The schedule record for {a.activity_code} does not name a responsible owner, so no "
                    "one is accountable for coordinating its prerequisites.",
                    field_evidence(ctx, a, ["owner_email"], evidence_type="ABSENCE"),
                    [f"activity:{a.id}"],
                )
            )
    return out


@rule(
    "OWNER_UNRESOLVED",
    "OWNERSHIP",
    "Owner reference cannot be resolved",
    "The owner named on the activity does not match any project user.",
    "HIGH",
    "REVIEW",
)
def owner_unresolved(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for u in ctx.unresolved:
        if u.from_type == "activities" and u.to_type == "USER":
            a = next((x for x in ctx.activities.values() if x.activity_code == u.from_key), None)
            if a and ctx.is_assessable(a):
                out.append(
                    _d(
                        cfg.code,
                        a.id,
                        f"owner:{u.to_value.lower()}",
                        f"{a.activity_code} owner '{u.to_value}' is not a known project user",
                        f"The owner value supplied for {a.activity_code} could not be matched to the project "
                        "directory, so the activity has no verifiable owner.",
                        field_evidence(ctx, a, ["owner_email"]),
                        [f"activity:{a.id}"],
                    )
                )
    return out


@rule(
    "TRADE_PARTNER_MISSING",
    "OWNERSHIP",
    "Trade partner missing",
    "No responsible trade partner is supplied for the activity.",
    "MEDIUM",
    "REVIEW",
)
def trade_partner_missing(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        if _req(ctx, a, "requires_trade_partner") and not ctx.declared_for(
            "activities", a.activity_code, "TRADE_PARTNER"
        ):
            out.append(
                _d(
                    cfg.code,
                    a.id,
                    "trade_partner",
                    f"{a.activity_code} has no trade partner",
                    f"No responsible company is recorded for {a.activity_code}.",
                    field_evidence(ctx, a, ["trade_partner_code"], evidence_type="ABSENCE"),
                    [f"activity:{a.id}"],
                )
            )
    return out


@rule(
    "TRADE_PARTNER_INACTIVE",
    "OWNERSHIP",
    "Referenced trade partner is inactive",
    "The activity's trade partner is not active in the project directory.",
    "HIGH",
    "REVIEW",
)
def trade_partner_inactive(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        tp = ctx.trade_partners.get(a.trade_partner_id) if a.trade_partner_id else None
        if tp and tp.status != "ACTIVE":
            out.append(
                _d(
                    cfg.code,
                    a.id,
                    f"trade_partner:{tp.id}",
                    f"{a.activity_code} is assigned to inactive trade partner {tp.external_reference}",
                    f"{tp.company_name} ({tp.external_reference}) has status {tp.status} in the project "
                    f"directory but is still assigned to {a.activity_code}.",
                    field_evidence(ctx, tp, ["status"]) + field_evidence(ctx, a, ["trade_partner_code"]),
                    [f"activity:{a.id}", f"trade_partner:{tp.id}"],
                )
            )
    return out


rule(
    "FINDING_OWNER_UNASSIGNED",
    "OWNERSHIP",
    "Critical finding has no action owner",
    "A CRITICAL/HIGH blocking or review finding has remained open without an assigned action owner longer "
    "than the configured threshold (wall-clock hours since detection).",
    "LOW",
    "INFORMATIONAL",
    params={"threshold_hours": 48},
    phase="workflow",
)(None)


# --------------------------------------------------------------------------------------- dependencies


def _fs(ctx: EngineContext):
    for dep in ctx.dependencies:
        if dep.dependency_type == "FS":
            yield dep, ctx.activities[dep.predecessor_activity_id], ctx.activities[dep.successor_activity_id]


def _dep_evidence(ctx: EngineContext, dep, pred: Activity, succ: Activity, fields_p, fields_s) -> list[EvidenceSpec]:
    ev = []
    sr = ctx.source_records.get(dep.source_record_id) if dep.source_record_id else None
    if sr:
        ev.append(
            EvidenceSpec(
                "RELATIONSHIP",
                sr.id,
                None,
                sr.external_id,
                f"Dependency {pred.activity_code} → {succ.activity_code} ({dep.dependency_type}) from "
                f"{dep.relationship_source}",
                sr.payload_sha256,
            )
        )
    return ev + field_evidence(ctx, pred, fields_p) + field_evidence(ctx, succ, fields_s)


@rule(
    "PREDECESSOR_INCOMPLETE",
    "DEPENDENCY",
    "Predecessor activity is incomplete",
    "A finish-to-start predecessor is not complete although it is past its planned finish, or the successor "
    "is already due to start.",
    "MEDIUM",
    "WARNING",
)
def predecessor_incomplete(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for dep, pred, succ in _fs(ctx):
        if not ctx.is_assessable(succ) or pred.status == "COMPLETE":
            continue
        behind = pred.planned_finish and pred.planned_finish < ctx.reference_date
        due = succ.planned_start and succ.planned_start <= ctx.reference_date
        if behind or due:
            out.append(
                _d(
                    cfg.code,
                    succ.id,
                    f"dependency:{dep.id}",
                    f"Predecessor {pred.activity_code} is not complete",
                    f"{succ.activity_code} depends (FS) on {pred.activity_code}, which is {pred.status}"
                    + (f" although its planned finish was {pred.planned_finish.isoformat()}" if behind else "")
                    + (f"; {succ.activity_code} is due to start {succ.planned_start.isoformat()}" if due else "")
                    + ".",
                    _dep_evidence(ctx, dep, pred, succ, ["status", "planned_finish"], ["planned_start"]),
                    [f"activity:{succ.id}", f"activity:{pred.id}"],
                )
            )
    return out


@rule(
    "PREDECESSOR_FINISH_AFTER_SUCCESSOR_START",
    "DEPENDENCY",
    "Predecessor finishes after successor starts",
    "An incomplete finish-to-start predecessor is planned to finish after the successor's planned start.",
    "HIGH",
    "REVIEW",
)
def predecessor_finish_after(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for dep, pred, succ in _fs(ctx):
        if not ctx.is_assessable(succ) or pred.status == "COMPLETE":
            continue
        if pred.planned_finish and succ.planned_start and pred.planned_finish > succ.planned_start:
            out.append(
                _d(
                    cfg.code,
                    succ.id,
                    f"dependency:{dep.id}",
                    f"{pred.activity_code} finishes after {succ.activity_code} is planned to start",
                    f"Finish-to-start logic requires {pred.activity_code} (planned finish "
                    f"{pred.planned_finish.isoformat()}) to finish before {succ.activity_code} starts "
                    f"({succ.planned_start.isoformat()}). The schedule records are inconsistent.",
                    _dep_evidence(ctx, dep, pred, succ, ["planned_finish"], ["planned_start"]),
                    [f"activity:{succ.id}", f"activity:{pred.id}"],
                )
            )
    return out


rule(
    "PREDECESSOR_BLOCKED",
    "DEPENDENCY",
    "Predecessor activity is blocked",
    "A finish-to-start predecessor is itself classified BLOCKED (evaluated after primary classification).",
    "MEDIUM",
    "WARNING",
    phase="post",
)(None)


def predecessor_blocked(ctx: EngineContext, cfg: RuleConfig, classes: dict[int, str]) -> list[Detection]:
    out = []
    for dep, pred, succ in _fs(ctx):
        if ctx.is_assessable(succ) and classes.get(pred.id) == "BLOCKED":
            out.append(
                _d(
                    cfg.code,
                    succ.id,
                    f"dependency:{dep.id}",
                    f"Predecessor {pred.activity_code} is BLOCKED",
                    f"{succ.activity_code} depends (FS) on {pred.activity_code}, which BuildSignal currently "
                    f"classifies as BLOCKED. Resolve the predecessor's blocking findings first.",
                    _dep_evidence(ctx, dep, pred, succ, ["activity_code"], ["activity_code"]),
                    [f"activity:{succ.id}", f"activity:{pred.id}"],
                )
            )
    return out


@rule(
    "DEPENDENCY_MISSING_ACTIVITY",
    "DEPENDENCY",
    "Dependency references a missing activity",
    "A schedule dependency names a predecessor or successor that does not exist.",
    "HIGH",
    "REVIEW",
)
def dependency_missing(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    codes = {a.activity_code: a for a in ctx.activities.values()}
    decl = {d.id: d for d in ctx.declared}
    for u in ctx.unresolved:
        if u.from_type != "dependencies":
            continue
        d = decl.get(u.declared_reference_id)
        attrs = json.loads(d.attributes_json) if d else {}
        other_code = attrs.get("successor") if u.to_value == attrs.get("predecessor") else attrs.get("predecessor")
        other = codes.get(other_code or "")
        aid = other.id if other and ctx.is_assessable(other) else None
        out.append(
            _d(
                cfg.code,
                aid,
                f"dependency:{u.from_key}:{u.to_value}",
                f"Dependency {u.from_key} references missing activity {u.to_value}",
                f"The dependency {u.from_key} names activity '{u.to_value}' in '{u.field_name}', which does not "
                "exist in the imported schedule. The logic tie cannot be evaluated.",
                record_evidence(ctx, u.source_record_id, ["predecessor", "successor"], "declared dependency"),
                [f"source_record:{u.source_record_id}"] + ([f"activity:{aid}"] if aid else []),
            )
        )
    return out


def _sccs(nodes: list[int], edges: dict[int, list[int]]) -> list[list[int]]:
    index: dict[int, int] = {}
    low: dict[int, int] = {}
    on_stack: set[int] = set()
    stack: list[int] = []
    result: list[list[int]] = []
    counter = [0]

    def strong(v: int) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in edges.get(v, []):
            if w not in index:
                strong(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == v:
                    break
            result.append(sorted(comp))

    for n in nodes:
        if n not in index:
            strong(n)
    return result


@rule(
    "DEPENDENCY_LOOP",
    "DEPENDENCY",
    "Dependency loop detected",
    "Schedule logic contains a cycle, so no valid sequence exists.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def dependency_loop(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    edges: dict[int, list[int]] = defaultdict(list)
    for dep in ctx.dependencies:
        edges[dep.predecessor_activity_id].append(dep.successor_activity_id)
    out = []
    for comp in _sccs(sorted(ctx.activities), edges):
        if len(comp) < 2:
            continue
        codes = [ctx.activities[i].activity_code for i in comp]
        deps = [d for d in ctx.dependencies if d.predecessor_activity_id in comp and d.successor_activity_id in comp]
        ev = []
        for dep in deps:
            sr = ctx.source_records.get(dep.source_record_id) if dep.source_record_id else None
            if sr:
                ev.append(
                    EvidenceSpec(
                        "RELATIONSHIP",
                        sr.id,
                        None,
                        sr.external_id,
                        f"Dependency {sr.external_id} from {dep.relationship_source}",
                        sr.payload_sha256,
                    )
                )
        for aid in comp:
            if ctx.is_assessable(ctx.activities[aid]):
                out.append(
                    _d(
                        cfg.code,
                        aid,
                        "loop:" + ",".join(codes),
                        "Dependency loop: " + " → ".join(codes),
                        f"Activities {', '.join(codes)} depend on each other in a cycle. The schedule logic "
                        "must be corrected before sequencing can be evaluated.",
                        ev or field_evidence(ctx, ctx.activities[aid], ["activity_code"]),
                        [f"activity:{i}" for i in comp],
                    )
                )
    return out


@rule(
    "SUCCESSOR_STARTED_BEFORE_PREDECESSOR",
    "DEPENDENCY",
    "Successor started before prerequisite complete",
    "A successor is recorded as started while its finish-to-start predecessor is incomplete.",
    "HIGH",
    "REVIEW",
)
def successor_started(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for dep, pred, succ in _fs(ctx):
        started = succ.status == "IN_PROGRESS" or succ.actual_start is not None
        if ctx.is_assessable(succ) and started and pred.status != "COMPLETE":
            out.append(
                _d(
                    cfg.code,
                    succ.id,
                    f"dependency:{dep.id}",
                    f"{succ.activity_code} started before {pred.activity_code} completed",
                    f"{succ.activity_code} is recorded as started while its FS predecessor {pred.activity_code} "
                    f"is {pred.status}. Either the progress data or the logic tie is inconsistent.",
                    _dep_evidence(ctx, dep, pred, succ, ["status"], ["status", "actual_start"]),
                    [f"activity:{succ.id}", f"activity:{pred.id}"],
                )
            )
    return out


# ------------------------------------------------------------------------------------- data integrity


def _from_targets(ctx: EngineContext, from_type: str, from_key: str) -> list[int | None]:
    return record_targets(ctx, from_type, from_key)


@rule(
    "REFERENCE_UNRESOLVED",
    "DATA_INTEGRITY",
    "Referenced record does not exist",
    "A source record references an activity, RFI, material, work area or trade partner that does not exist.",
    "HIGH",
    "REVIEW",
    scope="record",
)
def reference_unresolved(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for u in ctx.unresolved:
        if u.reason != "NOT_FOUND" or u.to_type == "USER" or u.from_type == "dependencies":
            continue
        for aid in _from_targets(ctx, u.from_type, u.from_key):
            out.append(
                _d(
                    cfg.code,
                    aid,
                    f"unresolved:{u.from_type}:{u.from_key}:{u.to_type}:{u.to_value}",
                    f"{u.from_key} references unknown {u.to_type.replace('_', ' ').lower()} '{u.to_value}'",
                    f"{u.from_key} ({u.from_type}) declares '{u.to_value}' in '{u.field_name}', but no "
                    f"{u.to_type.replace('_', ' ').lower()} with that identifier, documented mapping or external "
                    "reference exists. The relationship was not created.",
                    record_evidence(ctx, u.source_record_id, None, f"declares '{u.field_name}'")
                    + _quote_field(ctx, u.source_record_id, u.field_name),
                    [f"source_record:{u.source_record_id}"],
                )
            )
    return out


def _quote_field(ctx: EngineContext, sr_id: int, header: str) -> list[EvidenceSpec]:
    sr = ctx.source_records.get(sr_id)
    if not sr:
        return []
    raw = ctx.raw_payload(sr)
    if header not in raw:
        return []
    return [
        EvidenceSpec(
            "SOURCE_FIELD",
            sr.id,
            header,
            raw[header],
            f"{sr.source_file.original_filename} {sr.source_locator} · '{header}'",
            sr.payload_sha256,
        )
    ]


@rule(
    "AMBIGUOUS_REFERENCE",
    "DATA_INTEGRITY",
    "Multiple competing records match a reference",
    "A reference matches more than one candidate record; BuildSignal does not guess and creates no link.",
    "HIGH",
    "REVIEW",
    locked=True,
    scope="record",
)
def ambiguous_reference(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    kind_of = {"MATERIAL": "material", "RFI": "rfi", "SUBMITTAL": "submittal", "ACTIVITY": "activity"}
    coll_of = {
        "MATERIAL": (ctx.materials, "material_code"),
        "RFI": (ctx.rfis, "rfi_number"),
        "SUBMITTAL": (ctx.submittals, "submittal_number"),
        "ACTIVITY": (ctx.activities, "activity_code"),
    }
    out = []
    for u in ctx.unresolved:
        if u.reason != "AMBIGUOUS":
            continue
        cands = json.loads(u.candidates_json or "[]")
        targets: set[int] = set()
        kind = kind_of.get(u.to_type)
        for c in cands:
            if kind == "activity":
                if c in ctx.activities and ctx.is_assessable(ctx.activities[c]):
                    targets.add(c)
            elif kind:
                targets.update(ctx.activities_of(kind, c))
        targets.update(t for t in _from_targets(ctx, u.from_type, u.from_key) if t is not None)
        coll, col = coll_of.get(u.to_type, ({}, ""))
        labels = [getattr(coll[c], col) for c in cands if c in coll]
        ev = _quote_field(ctx, u.source_record_id, u.field_name)
        for c in cands:
            if c in coll:
                ev += field_evidence(
                    ctx,
                    coll[c],
                    ["external_reference"] if u.to_type != "ACTIVITY" else ["external_schedule_id"],
                    note="candidate",
                )
        for aid in sorted(targets) or [None]:
            out.append(
                _d(
                    cfg.code,
                    aid,
                    f"ambiguous:{u.from_type}:{u.from_key}:{u.to_value}",
                    f"{u.from_key} reference '{u.to_value}' matches {len(cands)} records",
                    f"{u.from_key} ({u.from_type}) references '{u.to_value}', which matches "
                    f"{', '.join(labels)}. Multiple candidates are never connected automatically; a documented "
                    "mapping or corrected source reference is required.",
                    ev,
                    [f"source_record:{u.source_record_id}"] + [f"{kind}:{c}" for c in cands],
                )
            )
    return out


@rule(
    "DUPLICATE_EXTERNAL_ID",
    "DATA_INTEGRITY",
    "Duplicate external ID",
    "Two or more records of the same type share an external reference, so cross-system matching on it is unreliable.",
    "HIGH",
    "REVIEW",
    scope="record",
)
def duplicate_external_id(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    groups = [
        ("activity", ctx.activities, "activity_code", "external_schedule_id"),
        ("rfi", ctx.rfis, "rfi_number", "external_reference"),
        ("submittal", ctx.submittals, "submittal_number", "external_reference"),
        ("material", ctx.materials, "material_code", "external_reference"),
    ]
    for kind, coll, code_col, ext_col in groups:
        by_ext: dict[str, list] = defaultdict(list)
        for obj in coll.values():
            v = getattr(obj, ext_col)
            if v:
                by_ext[v].append(obj)
        for ext, objs in sorted(by_ext.items()):
            if len(objs) < 2:
                continue
            objs.sort(key=lambda o: getattr(o, code_col))
            codes = [getattr(o, code_col) for o in objs]
            targets: set[int] = set()
            for o in objs:
                targets.update(t for t in ctx.targets(kind, o.id) if t is not None)
            ev = [e for o in objs for e in field_evidence(ctx, o, [code_col, ext_col])]
            for aid in sorted(targets) or [None]:
                out.append(
                    _d(
                        cfg.code,
                        aid,
                        f"dup:{kind}:{ext}",
                        f"External ID '{ext}' is shared by {', '.join(codes)}",
                        f"{len(objs)} {kind} records ({', '.join(codes)}) carry the same external reference "
                        f"'{ext}'. Any other system that identifies them by '{ext}' cannot be matched reliably.",
                        ev,
                        [f"{kind}:{o.id}" for o in objs],
                    )
                )
    return out


@rule(
    "DUPLICATE_REVISION",
    "DATA_INTEGRITY",
    "Duplicate revision received",
    "The same revision of a record with identical content was received in more than one file.",
    "LOW",
    "INFORMATIONAL",
    scope="record",
)
def duplicate_revision(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for dup in _revision_analysis(ctx)["duplicates"]:
        ev = [e for sr in dup["versions"] for e in record_evidence(ctx, sr.id, None, "identical content")]
        for aid in record_targets(ctx, dup["record_type"], dup["external_id"]):
            out.append(
                _d(
                    cfg.code,
                    aid,
                    f"duprev:{dup['record_type']}:{dup['external_id']}:{dup['revision']}",
                    f"{dup['external_id']} rev {dup['revision']} received {len(dup['versions'])} times",
                    f"Identical copies of {dup['external_id']} revision {dup['revision']} arrived in "
                    f"{len({s.source_file_id for s in dup['versions']})} files. No data conflict; recorded for "
                    "integration monitoring.",
                    ev,
                    [f"source_record:{s.id}" for s in dup["versions"]],
                )
            )
    return out


@rule(
    "REVISION_CONFLICT",
    "DATA_INTEGRITY",
    "Conflicting revisions",
    "Two versions of the same record with the same revision number contain different values.",
    "HIGH",
    "REVIEW",
    locked=True,
    scope="record",
)
def revision_conflict(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for c in _revision_analysis(ctx)["conflicts"]:
        if c["record_type"] == "rfis" and "status" in c["differing"]:
            continue  # reported by RFI_STATUS_CONFLICT
        fields = c["differing"][:4]
        ev = [e for sr in c["versions"] for e in record_evidence(ctx, sr.id, fields, "conflicting version")]
        for aid in record_targets(ctx, c["record_type"], c["external_id"]):
            out.append(
                _d(
                    cfg.code,
                    aid,
                    f"conflict:{c['record_type']}:{c['external_id']}:{c['revision']}",
                    f"{c['external_id']} rev {c['revision']} has conflicting values ({', '.join(fields)})",
                    f"{len(c['versions'])} versions of {c['external_id']} share revision {c['revision']} but "
                    f"differ in: {', '.join(c['differing'])}. The first applied version is retained; the "
                    "conflicting version was stored but not applied.",
                    ev,
                    [f"source_record:{s.id}" for s in c["versions"]],
                )
            )
    return out


@rule(
    "ORPHANED_RECORD",
    "DATA_INTEGRITY",
    "Orphaned record",
    "A submittal, material or inspection has no activity relationship, or a delivery has no resolvable material.",
    "LOW",
    "INFORMATIONAL",
    scope="project",
)
def orphaned_record(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for kind, coll, col, field in (
        ("submittal", ctx.submittals, "submittal_number", "related_activities"),
        ("material", ctx.materials, "material_code", "related_activities"),
        ("inspection", ctx.inspections, "inspection_code", "related_activities"),
    ):
        for obj in sorted(coll.values(), key=lambda o: getattr(o, col)):
            if not ctx.activities_of(kind, obj.id, assessable_only=False):
                out.append(
                    _d(
                        cfg.code,
                        None,
                        f"orphan:{kind}:{obj.id}",
                        f"{getattr(obj, col)} is not linked to any activity",
                        f"{kind.title()} {getattr(obj, col)} has no valid relationship to a schedule activity.",
                        field_evidence(ctx, obj, [col, field]),
                        [f"{kind}:{obj.id}"],
                    )
                )
    for d in sorted(ctx.deliveries.values(), key=lambda o: o.delivery_code):
        if d.material_id is None:
            out.append(
                _d(
                    cfg.code,
                    None,
                    f"orphan:delivery:{d.id}",
                    f"{d.delivery_code} is not linked to a material",
                    f"Delivery {d.delivery_code} could not be connected to exactly one material record.",
                    field_evidence(ctx, d, ["delivery_code", "material_ref"]),
                    [f"delivery:{d.id}"],
                )
            )
    return out


@rule(
    "MISSING_PROVENANCE",
    "DATA_INTEGRITY",
    "Missing source provenance",
    "A canonical record has no link to the source file and row it came from.",
    "HIGH",
    "REVIEW",
    locked=True,
    scope="record",
)
def missing_provenance(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for kind, coll, col in (
        ("activity", ctx.activities, "activity_code"),
        ("rfi", ctx.rfis, "rfi_number"),
        ("submittal", ctx.submittals, "submittal_number"),
        ("material", ctx.materials, "material_code"),
        ("delivery", ctx.deliveries, "delivery_code"),
        ("inspection", ctx.inspections, "inspection_code"),
    ):
        for obj in sorted(coll.values(), key=lambda o: getattr(o, col)):
            if obj.source_record_id is None or obj.source_record_id not in ctx.source_records:
                targets = ctx.targets(kind, obj.id) or [None]
                for aid in targets:
                    out.append(
                        _d(
                            cfg.code,
                            aid,
                            f"provenance:{kind}:{obj.id}",
                            f"{getattr(obj, col)} has no source provenance",
                            f"{kind.title()} {getattr(obj, col)} cannot be traced to a source file, row and hash. "
                            "Its values are unverifiable and require review.",
                            field_evidence(ctx, obj, [col]),
                            [f"{kind}:{obj.id}"],
                        )
                    )
    return out


@rule(
    "INVALID_DATE_ORDER",
    "DATA_INTEGRITY",
    "Invalid date ordering on a record",
    "Dates on a record are in an impossible order (e.g. RFI due before it was submitted).",
    "MEDIUM",
    "REVIEW",
    scope="record",
)
def invalid_date_order(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    checks = []
    for r in ctx.rfis.values():
        if r.submitted_date and r.due_date and r.due_date < r.submitted_date:
            checks.append(("rfi", r, r.rfi_number, ["submitted_date", "due_date"], "due date precedes submitted date"))
        if r.submitted_date and r.response_date and r.response_date < r.submitted_date:
            checks.append(
                ("rfi", r, r.rfi_number, ["submitted_date", "response_date"], "response date precedes submitted date")
            )
    for s in ctx.submittals.values():
        if s.submitted_date and s.review_date and s.review_date < s.submitted_date:
            checks.append(
                (
                    "submittal",
                    s,
                    s.submittal_number,
                    ["submitted_date", "review_date"],
                    "review date precedes submitted date",
                )
            )
    for a in ctx.activities.values():
        if a.actual_start and a.actual_finish and a.actual_finish < a.actual_start:
            checks.append(
                (
                    "activity",
                    a,
                    a.activity_code,
                    ["actual_start", "actual_finish"],
                    "actual finish precedes actual start",
                )
            )
    out = []
    for kind, obj, label, fields, why in sorted(checks, key=lambda c: c[2]):
        for aid in ctx.targets(kind, obj.id) or [None]:
            out.append(
                _d(
                    cfg.code,
                    aid,
                    f"dates:{kind}:{obj.id}:{fields[1]}",
                    f"{label}: {why}",
                    f"{label} has inconsistent dates: {why}.",
                    field_evidence(ctx, obj, fields),
                    [f"{kind}:{obj.id}"],
                )
            )
    return out


def _is_open(kind: str, obj: Any, ctx: EngineContext) -> bool:
    if kind == "rfi":
        return obj.status in ctx.configs["RFI_BLOCKING_OPEN"].params.get("open_statuses", ["OPEN"])
    if kind == "submittal":
        return obj.status in ("NOT_SUBMITTED", "SUBMITTED", "UNDER_REVIEW", "UNKNOWN")
    if kind == "delivery":
        return obj.delivery_status not in ("DELIVERED", "CANCELLED")
    if kind == "inspection":
        return obj.status not in ("COMPLETED", "CANCELLED")
    return False


@rule(
    "STALE_RECORD",
    "DATA_INTEGRITY",
    "Stale open record",
    "An open record has not been updated in the source system within the configured number of days.",
    "MEDIUM",
    "WARNING",
    params={"stale_after_days": 30},
    scope="record",
)
def stale_record(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    limit = int(cfg.params.get("stale_after_days", 30))
    out = []
    for kind, coll, col in (
        ("rfi", ctx.rfis, "rfi_number"),
        ("submittal", ctx.submittals, "submittal_number"),
        ("delivery", ctx.deliveries, "delivery_code"),
        ("inspection", ctx.inspections, "inspection_code"),
    ):
        for obj in sorted(coll.values(), key=lambda o: getattr(o, col)):
            sr = ctx.source_records.get(obj.source_record_id) if obj.source_record_id else None
            if not sr or not _is_open(kind, obj, ctx):
                continue
            ts = sr.source_timestamp or sr.created_at
            age = (ctx.reference_date - ts.date()).days
            if age > limit:
                for aid in ctx.targets(kind, obj.id) or [None]:
                    out.append(
                        _d(
                            cfg.code,
                            aid,
                            f"stale:{kind}:{obj.id}",
                            f"{getattr(obj, col)} not updated for {age} days",
                            f"{getattr(obj, col)} is still open but its source record was last modified "
                            f"{ts.date().isoformat()}, {age} days before the reference date (threshold {limit}).",
                            field_evidence(ctx, obj, ["source_timestamp"]),
                            [f"{kind}:{obj.id}"],
                        )
                    )
    return out


@rule(
    "INCONSISTENT_SOURCE_TIMESTAMPS",
    "DATA_INTEGRITY",
    "Inconsistent source timestamps",
    "A source timestamp is later than the reference date, or a higher revision carries an older timestamp than a "
    "lower revision.",
    "MEDIUM",
    "REVIEW",
    scope="record",
)
def inconsistent_timestamps(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    limit = ctx.end_of_reference_day
    for (rtype, ext_id), versions in sorted(ctx.history.items()):
        stamped = [v for v in versions if v.source_timestamp]
        problems = []
        future = [v for v in stamped if v.source_timestamp > limit]
        if future:
            problems.append(("future", future))
        ordered = sorted(stamped, key=lambda v: (v.source_revision, v.id))
        inverted = [
            (lo, hi)
            for i, lo in enumerate(ordered)
            for hi in ordered[i + 1 :]
            if hi.source_revision > lo.source_revision and hi.source_timestamp < lo.source_timestamp
        ]
        if inverted:
            problems.append(("inverted", [inverted[0][0], inverted[0][1]]))
        if not problems:
            continue
        why = []
        ev = []
        for kind, srs in problems:
            if kind == "future":
                why.append(
                    f"timestamp {srs[0].source_timestamp.isoformat()} is after the reference date "
                    f"{ctx.reference_date.isoformat()}"
                )
            else:
                why.append(
                    f"revision {srs[1].source_revision} is stamped {srs[1].source_timestamp.isoformat()}, "
                    f"earlier than revision {srs[0].source_revision} ({srs[0].source_timestamp.isoformat()})"
                )
            for sr in srs:
                ev += record_evidence(ctx, sr.id, ["source_timestamp", "source_revision"], "source timestamp")
        for aid in record_targets(ctx, rtype, ext_id):
            out.append(
                _d(
                    cfg.code,
                    aid,
                    f"timestamps:{rtype}:{ext_id}",
                    f"{ext_id} has inconsistent source timestamps",
                    f"{ext_id}: " + "; ".join(why) + ". Record recency cannot be trusted.",
                    ev,
                    [f"source_record:{v.id}" for v in versions],
                )
            )
    return out


@rule(
    "REQUIREMENT_PROFILE_MISSING",
    "CONFIGURATION",
    "No requirement profile for trade",
    "No requirement profile is configured for the activity's trade, so its prerequisites cannot be confirmed. "
    "BuildSignal does not assume that nothing is required.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def requirement_profile_missing(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        if a.trade_type and a.trade_type not in ctx.profiles:
            out.append(
                _d(
                    cfg.code,
                    a.id,
                    f"profile:{a.trade_type}",
                    f"No requirement profile configured for trade {a.trade_type}",
                    f"{a.activity_code} has trade {a.trade_type}, for which no requirement profile exists. "
                    "Required records cannot be determined, so the activity cannot be confirmed as ready.",
                    field_evidence(ctx, a, ["trade_type"])
                    + [config_evidence(f"requirement_profiles: no entry for trade '{a.trade_type}'")],
                    [f"activity:{a.id}"],
                )
            )
    return out


# ------------------------------------------------------------------------------------------- schedule


@rule(
    "SCHEDULE_FINISH_BEFORE_START",
    "SCHEDULE",
    "Planned finish precedes planned start",
    "The activity's planned finish date is earlier than its planned start date.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def schedule_finish_before_start(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    return [
        _d(
            cfg.code,
            a.id,
            "dates",
            f"{a.activity_code} planned finish precedes planned start",
            f"{a.activity_code} is planned to start {a.planned_start.isoformat()} but finish "
            f"{a.planned_finish.isoformat()}. The schedule record is invalid.",
            field_evidence(ctx, a, ["planned_start", "planned_finish"]),
            [f"activity:{a.id}"],
        )
        for a in _acts(ctx)
        if a.planned_start and a.planned_finish and a.planned_finish < a.planned_start
    ]


@rule(
    "SCHEDULE_MISSING_START",
    "SCHEDULE",
    "Activity lacks a planned start",
    "The activity has no planned start date.",
    "HIGH",
    "REVIEW",
    locked=True,
)
def schedule_missing_start(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    return [
        _d(
            cfg.code,
            a.id,
            "planned_start",
            f"{a.activity_code} has no planned start date",
            f"{a.activity_code} cannot be placed in a lookahead or compared with need dates without a planned start.",
            field_evidence(ctx, a, ["planned_start"], evidence_type="ABSENCE"),
            [f"activity:{a.id}"],
        )
        for a in _acts(ctx)
        if not a.planned_start
    ]


@rule(
    "SCHEDULE_PAST_NOT_STARTED",
    "SCHEDULE",
    "Planned start has passed but activity not started",
    "The planned start is before the reference date and the activity is still marked not started.",
    "MEDIUM",
    "WARNING",
)
def schedule_past_not_started(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    return [
        _d(
            cfg.code,
            a.id,
            "past_start",
            f"{a.activity_code} should have started {a.planned_start.isoformat()}",
            f"{a.activity_code} was planned to start {a.planned_start.isoformat()}, before the reference date "
            f"{ctx.reference_date.isoformat()}, but is still NOT_STARTED with no actual start.",
            field_evidence(ctx, a, ["planned_start", "status", "actual_start"]),
            [f"activity:{a.id}"],
        )
        for a in _acts(ctx)
        if a.status == "NOT_STARTED" and a.planned_start and a.planned_start < ctx.reference_date and not a.actual_start
    ]


@rule(
    "SCHEDULE_MISSING_TRADE_OR_AREA",
    "SCHEDULE",
    "Schedule record missing trade or work area",
    "The activity has no trade, or no work area where the requirement profile requires one.",
    "MEDIUM",
    "REVIEW",
)
def schedule_missing_trade_area(ctx: EngineContext, cfg: RuleConfig) -> list[Detection]:
    out = []
    for a in _acts(ctx):
        missing = []
        if not a.trade_type:
            missing.append("trade_type")
        if _req(ctx, a, "requires_work_area") and not ctx.declared_for("activities", a.activity_code, "WORK_AREA"):
            missing.append("area_code")
        if missing:
            names = " and ".join("trade" if m == "trade_type" else "work area" for m in missing)
            out.append(
                _d(
                    cfg.code,
                    a.id,
                    "trade_area:" + ",".join(missing),
                    f"{a.activity_code} has no {names}",
                    f"The schedule record for {a.activity_code} does not supply a {names}; requirement checks "
                    "and lookahead grouping cannot be completed.",
                    field_evidence(ctx, a, missing, evidence_type="ABSENCE"),
                    [f"activity:{a.id}"],
                )
            )
    return out
