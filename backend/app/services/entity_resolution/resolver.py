"""Cross-system entity resolution.

Every relationship between canonical records is derived from a *declared reference* made by a source
record. Matching is deterministic and ordered by reliability:

  1. EXACT_ID           - the value equals the target's canonical identifier            (confidence 1.00)
  2. PROJECT_MAPPING    - a documented project-specific id mapping exists               (confidence 1.00)
  3. EXTERNAL_REFERENCE - the value equals exactly one target's external reference      (confidence 0.95)

If no candidate is found the reference is NOT_FOUND. If more than one candidate matches at the same
step it is AMBIGUOUS and **no link is created** — multiple candidates are never silently connected.
There is no fuzzy or similarity matching.

Resolution is idempotent: link tables and derived foreign keys are rebuilt from declarations on every
pass, so references resolve correctly regardless of import order.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.hashing import canonical_json
from app.models import (
    Activity,
    ActivityDependency,
    ActivityInspection,
    ActivityMaterial,
    ActivityRfi,
    ActivitySubmittal,
    DeclaredReference,
    Delivery,
    IdMapping,
    Inspection,
    Material,
    Rfi,
    SourceRecord,
    Submittal,
    TradePartner,
    UnresolvedReference,
    User,
    WorkArea,
)

CONFIDENCE = {"EXACT_ID": 1.0, "PROJECT_MAPPING": 1.0, "EXTERNAL_REFERENCE": 0.95}

# record_type of the "from" side -> model + key column
FROM_MODELS = {
    "activities": (Activity, "activity_code"),
    "rfis": (Rfi, "rfi_number"),
    "submittals": (Submittal, "submittal_number"),
    "materials": (Material, "material_code"),
    "deliveries": (Delivery, "delivery_code"),
    "inspections": (Inspection, "inspection_code"),
}

MAPPING_RECORD_TYPE = {
    "ACTIVITY": "activities",
    "RFI": "rfis",
    "MATERIAL": "materials",
    "SUBMITTAL": "submittals",
    "WORK_AREA": "work_areas",
    "TRADE_PARTNER": "trade_partners",
    "USER": "users",
}


@dataclass
class Index:
    by_code: dict[str, int]
    by_external: dict[str, list[int]] = field(default_factory=dict)

    @staticmethod
    def build(rows: list[tuple[int, str, str | None]], case_insensitive: bool = False) -> Index:
        by_code: dict[str, int] = {}
        by_ext: dict[str, list[int]] = defaultdict(list)
        for rid, code, ext in rows:
            by_code[code.lower() if case_insensitive else code] = rid
            if ext:
                by_ext[ext.lower() if case_insensitive else ext].append(rid)
        return Index(by_code, dict(by_ext))


@dataclass
class Resolution:
    target_id: int | None
    method: str | None
    reason: str | None = None  # NOT_FOUND | AMBIGUOUS
    candidates: list[int] = field(default_factory=list)


def _resolve(
    value: str,
    idx: Index,
    mappings: dict[tuple[str, str], str],
    record_type: str,
    source_system: str,
    case_insensitive: bool = False,
) -> Resolution:
    key = value.lower() if case_insensitive else value
    if key in idx.by_code:
        return Resolution(idx.by_code[key], "EXACT_ID")
    mapped = mappings.get((source_system, value)) or mappings.get(("*", value))
    if mapped is not None:
        mk = mapped.lower() if case_insensitive else mapped
        if mk in idx.by_code:
            return Resolution(idx.by_code[mk], "PROJECT_MAPPING")
        return Resolution(None, None, "NOT_FOUND")
    candidates = idx.by_external.get(key, [])
    if len(candidates) == 1:
        return Resolution(candidates[0], "EXTERNAL_REFERENCE")
    if len(candidates) > 1:
        return Resolution(None, None, "AMBIGUOUS", sorted(candidates))
    return Resolution(None, None, "NOT_FOUND")


def resolve_project(db: Session, project_id: int) -> dict[str, Any]:
    acts = db.execute(
        select(Activity.id, Activity.activity_code, Activity.external_schedule_id).where(
            Activity.project_id == project_id
        )
    ).all()
    indexes: dict[str, Index] = {
        "ACTIVITY": Index.build([tuple(r) for r in acts]),
        "RFI": Index.build(
            [
                tuple(r)
                for r in db.execute(
                    select(Rfi.id, Rfi.rfi_number, Rfi.external_reference).where(Rfi.project_id == project_id)
                ).all()
            ]
        ),
        "SUBMITTAL": Index.build(
            [
                tuple(r)
                for r in db.execute(
                    select(Submittal.id, Submittal.submittal_number, Submittal.external_reference).where(
                        Submittal.project_id == project_id
                    )
                ).all()
            ]
        ),
        "MATERIAL": Index.build(
            [
                tuple(r)
                for r in db.execute(
                    select(Material.id, Material.material_code, Material.external_reference).where(
                        Material.project_id == project_id
                    )
                ).all()
            ]
        ),
        "WORK_AREA": Index.build(
            [
                (r[0], r[1], None)
                for r in db.execute(
                    select(WorkArea.id, WorkArea.area_code).where(WorkArea.project_id == project_id)
                ).all()
            ]
        ),
        "TRADE_PARTNER": Index.build(
            [
                (r[0], r[1], None)
                for r in db.execute(
                    select(TradePartner.id, TradePartner.external_reference).where(
                        TradePartner.project_id == project_id
                    )
                ).all()
            ]
        ),
        "USER": Index.build(
            [(r[0], r[1], None) for r in db.execute(select(User.id, User.email)).all()], case_insensitive=True
        ),
    }
    mappings: dict[str, dict[tuple[str, str], str]] = defaultdict(dict)
    for m in db.execute(select(IdMapping).where(IdMapping.project_id == project_id)).scalars():
        mappings[m.record_type][(m.source_system, m.external_value)] = m.canonical_value

    # Rebuild derived state.
    act_ids = [a[0] for a in acts]
    for link in (ActivityRfi, ActivitySubmittal, ActivityMaterial, ActivityInspection):
        if act_ids:
            db.execute(delete(link).where(link.activity_id.in_(act_ids)))
    db.execute(delete(ActivityDependency).where(ActivityDependency.project_id == project_id))
    db.execute(delete(UnresolvedReference).where(UnresolvedReference.project_id == project_id))
    db.query(Activity).filter(Activity.project_id == project_id).update(
        {Activity.work_area_id: None, Activity.trade_partner_id: None, Activity.owner_id: None}
    )
    db.query(Inspection).filter(Inspection.project_id == project_id).update({Inspection.work_area_id: None})
    db.query(Delivery).filter(Delivery.project_id == project_id).update({Delivery.material_id: None})
    db.flush()

    from_ids: dict[str, dict[str, int]] = {}
    for rtype, (model, col) in FROM_MODELS.items():
        from_ids[rtype] = {
            code: rid
            for rid, code in db.execute(
                select(model.id, getattr(model, col)).where(model.project_id == project_id)
            ).all()
        }

    decls = (
        db.execute(
            select(DeclaredReference).where(DeclaredReference.project_id == project_id).order_by(DeclaredReference.id)
        )
        .scalars()
        .all()
    )
    sr_meta = {
        sr_id: (system, fname, loc)
        for sr_id, system, fname, loc in db.execute(
            select(
                SourceRecord.id, SourceRecord.source_system, SourceRecord.record_type, SourceRecord.source_locator
            ).where(SourceRecord.project_id == project_id)
        ).all()
    }

    stats = {"declared": len(decls), "linked": 0, "not_found": 0, "ambiguous": 0}
    seen_links: set[tuple[str, int, int]] = set()
    seen_deps: set[tuple[int, int]] = set()

    def unresolved(d: DeclaredReference, res: Resolution, to_type: str, to_value: str, field_name: str) -> None:
        db.add(
            UnresolvedReference(
                project_id=project_id,
                declared_reference_id=d.id,
                source_record_id=d.source_record_id,
                from_type=d.from_type,
                from_key=d.from_key,
                to_type=to_type,
                to_value=to_value,
                field_name=field_name,
                reason=res.reason or "NOT_FOUND",
                candidates_json=json.dumps(res.candidates),
            )
        )
        stats["not_found" if res.reason != "AMBIGUOUS" else "ambiguous"] += 1

    for d in decls:
        system, _rtype, locator = sr_meta.get(d.source_record_id, ("UNKNOWN", d.from_type, "?"))
        rel_source = f"{system} {locator} · '{d.field_name}'"
        if d.from_type == "dependencies":
            attrs = json.loads(d.attributes_json or "{}")
            pred_val, succ_val = attrs.get("predecessor"), attrs.get("successor")
            pred = _resolve(pred_val, indexes["ACTIVITY"], mappings["activities"], "activities", system)
            succ = _resolve(succ_val, indexes["ACTIVITY"], mappings["activities"], "activities", system)
            if pred.target_id is None:
                unresolved(d, pred, "ACTIVITY", pred_val, attrs.get("predecessor_field", "Predecessor"))
            if succ.target_id is None:
                unresolved(d, succ, "ACTIVITY", succ_val, d.field_name)
            if pred.target_id and succ.target_id and pred.target_id != succ.target_id:
                pair = (pred.target_id, succ.target_id)
                if pair not in seen_deps:
                    seen_deps.add(pair)
                    db.add(
                        ActivityDependency(
                            project_id=project_id,
                            predecessor_activity_id=pair[0],
                            successor_activity_id=pair[1],
                            dependency_type=attrs.get("dependency_type", "FS"),
                            relationship_source=rel_source,
                            source_record_id=d.source_record_id,
                        )
                    )
                    stats["linked"] += 1
            continue

        from_id = from_ids.get(d.from_type, {}).get(d.from_key)
        if from_id is None:
            continue
        idx = indexes.get(d.to_type)
        if idx is None:
            continue
        res = _resolve(
            d.to_value,
            idx,
            mappings[MAPPING_RECORD_TYPE[d.to_type]],
            d.to_type,
            system,
            case_insensitive=d.to_type == "USER",
        )
        if res.target_id is None:
            unresolved(d, res, d.to_type, d.to_value, d.field_name)
            continue
        stats["linked"] += 1
        conf = CONFIDENCE[res.method]
        common = {
            "match_method": res.method,
            "confidence": conf,
            "relationship_source": rel_source,
            "source_record_id": d.source_record_id,
        }
        t = d.to_type
        if d.from_type == "activities":
            act = db.get(Activity, from_id)
            if t == "WORK_AREA":
                act.work_area_id = res.target_id
            elif t == "TRADE_PARTNER":
                act.trade_partner_id = res.target_id
            elif t == "USER":
                act.owner_id = res.target_id
            elif t == "RFI" and ("rfi", from_id, res.target_id) not in seen_links:
                seen_links.add(("rfi", from_id, res.target_id))
                db.add(ActivityRfi(activity_id=from_id, rfi_id=res.target_id, **common))
        elif t == "ACTIVITY":
            kind = {"rfis": "rfi", "submittals": "submittal", "materials": "material", "inspections": "inspection"}.get(
                d.from_type
            )
            key = (kind, res.target_id, from_id)
            if kind is None or key in seen_links:
                continue
            seen_links.add(key)
            model = {
                "rfi": ActivityRfi,
                "submittal": ActivitySubmittal,
                "material": ActivityMaterial,
                "inspection": ActivityInspection,
            }[kind]
            db.add(model(activity_id=res.target_id, **{f"{kind}_id": from_id}, **common))
        elif d.from_type == "deliveries" and t == "MATERIAL":
            db.get(Delivery, from_id).material_id = res.target_id
        elif d.from_type == "inspections" and t == "WORK_AREA":
            db.get(Inspection, from_id).work_area_id = res.target_id
    db.flush()
    stats["summary"] = canonical_json(stats)
    return stats
