"""In-memory, read-only snapshot of one project's records used by the deterministic rules."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Activity,
    ActivityDependency,
    ActivityInspection,
    ActivityMaterial,
    ActivityRfi,
    ActivitySubmittal,
    DeclaredReference,
    Delivery,
    Inspection,
    Material,
    Project,
    RequirementProfile,
    Rfi,
    SourceRecord,
    Submittal,
    TradePartner,
    UnresolvedReference,
    User,
    WorkArea,
)


@dataclass
class RuleConfig:
    code: str
    version: int
    enabled: bool
    severity: str
    effect: str
    params: dict[str, Any]


RECORD_TYPE_OF = {
    "activity": "activities",
    "rfi": "rfis",
    "submittal": "submittals",
    "material": "materials",
    "delivery": "deliveries",
    "inspection": "inspections",
    "trade_partner": "trade_partners",
}


@dataclass
class EngineContext:
    project: Project
    reference_date: date
    now: datetime
    configs: dict[str, RuleConfig]
    activities: dict[int, Activity]
    rfis: dict[int, Rfi]
    submittals: dict[int, Submittal]
    materials: dict[int, Material]
    deliveries: dict[int, Delivery]
    inspections: dict[int, Inspection]
    trade_partners: dict[int, TradePartner]
    users: dict[int, User]
    work_areas: dict[int, WorkArea]
    profiles: dict[str, RequirementProfile]
    source_records: dict[int, SourceRecord]
    dependencies: list[ActivityDependency]
    unresolved: list[UnresolvedReference]
    declared: list[DeclaredReference]
    links: dict[str, dict[int, list[Any]]] = field(default_factory=dict)  # kind -> activity_id -> link rows
    reverse: dict[str, dict[int, list[int]]] = field(default_factory=dict)  # kind -> record_id -> activity ids
    deliveries_by_material: dict[int, list[Delivery]] = field(default_factory=dict)
    history: dict[tuple[str, str], list[SourceRecord]] = field(default_factory=dict)

    @property
    def end_of_reference_day(self) -> datetime:
        return datetime.combine(self.reference_date, time(23, 59, 59))

    def is_assessable(self, activity: Activity) -> bool:
        return activity.status != "COMPLETE"

    def assessable_ids(self) -> list[int]:
        return [a.id for a in self.activities.values() if self.is_assessable(a)]

    def linked(self, kind: str, activity_id: int) -> list[Any]:
        return self.links.get(kind, {}).get(activity_id, [])

    def activities_of(self, kind: str, record_id: int, assessable_only: bool = True) -> list[int]:
        ids = self.reverse.get(kind, {}).get(record_id, [])
        if assessable_only:
            ids = [i for i in ids if self.is_assessable(self.activities[i])]
        return sorted(set(ids))

    def targets(self, kind: str, record_id: int) -> list[int | None]:
        """Activities a record-level finding attaches to; ``[None]`` means a project-level finding."""
        if kind == "activity":
            act = self.activities.get(record_id)
            return [record_id] if act and self.is_assessable(act) else []
        if kind == "delivery":
            d = self.deliveries[record_id]
            ids = self.activities_of("material", d.material_id) if d.material_id else []
        else:
            ids = self.activities_of(kind, record_id)
        return list(ids) if ids else [None]

    def declared_for(self, from_type: str, from_key: str, to_type: str) -> list[DeclaredReference]:
        return [
            d for d in self.declared if d.from_type == from_type and d.from_key == from_key and d.to_type == to_type
        ]

    def raw_payload(self, sr: SourceRecord) -> dict[str, str]:
        return json.loads(sr.raw_payload_json)

    def field_map(self, sr: SourceRecord) -> dict[str, str]:
        return json.loads(sr.field_map_json)


def build_context(
    db: Session, project_id: int, reference_date: date, configs: dict[str, RuleConfig], now: datetime
) -> EngineContext:
    pid = project_id

    def by_id(model):
        return {o.id: o for o in db.execute(select(model).where(model.project_id == pid)).scalars()}

    activities = by_id(Activity)
    ctx = EngineContext(
        project=db.get(Project, pid),
        reference_date=reference_date,
        now=now,
        configs=configs,
        activities=activities,
        rfis=by_id(Rfi),
        submittals=by_id(Submittal),
        materials=by_id(Material),
        deliveries=by_id(Delivery),
        inspections=by_id(Inspection),
        trade_partners=by_id(TradePartner),
        users={u.id: u for u in db.execute(select(User)).scalars()},
        work_areas=by_id(WorkArea),
        profiles={
            p.trade_type: p
            for p in db.execute(select(RequirementProfile).where(RequirementProfile.project_id == pid)).scalars()
        },
        source_records=by_id(SourceRecord),
        dependencies=list(
            db.execute(
                select(ActivityDependency).where(ActivityDependency.project_id == pid).order_by(ActivityDependency.id)
            ).scalars()
        ),
        unresolved=list(
            db.execute(
                select(UnresolvedReference)
                .where(UnresolvedReference.project_id == pid)
                .order_by(UnresolvedReference.id)
            ).scalars()
        ),
        declared=list(
            db.execute(
                select(DeclaredReference).where(DeclaredReference.project_id == pid).order_by(DeclaredReference.id)
            ).scalars()
        ),
    )
    act_ids = list(activities)
    for kind, model, col in (
        ("rfi", ActivityRfi, "rfi_id"),
        ("submittal", ActivitySubmittal, "submittal_id"),
        ("material", ActivityMaterial, "material_id"),
        ("inspection", ActivityInspection, "inspection_id"),
    ):
        fwd: dict[int, list[Any]] = defaultdict(list)
        rev: dict[int, list[int]] = defaultdict(list)
        if act_ids:
            for link in db.execute(select(model).where(model.activity_id.in_(act_ids)).order_by(model.id)).scalars():
                fwd[link.activity_id].append(link)
                rev[getattr(link, col)].append(link.activity_id)
        ctx.links[kind] = dict(fwd)
        ctx.reverse[kind] = dict(rev)
    dbm: dict[int, list[Delivery]] = defaultdict(list)
    for d in sorted(ctx.deliveries.values(), key=lambda x: x.id):
        if d.material_id:
            dbm[d.material_id].append(d)
    ctx.deliveries_by_material = dict(dbm)
    hist: dict[tuple[str, str], list[SourceRecord]] = defaultdict(list)
    for sr in sorted(ctx.source_records.values(), key=lambda s: s.id):
        hist[(sr.record_type, sr.external_id)].append(sr)
    ctx.history = dict(hist)
    return ctx
