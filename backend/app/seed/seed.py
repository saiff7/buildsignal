"""Idempotent demo seed for Harbor Point Commercial Tower.

Project configuration (project, work areas, requirement profiles, id mappings, demo users) is created
directly. Operational records are imported through the real ingestion pipeline from generated source
files, so every normalised record carries genuine provenance. Re-running the seed creates nothing new:
configuration is get-or-create and identical files are idempotent by SHA-256.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, get_settings
from app.models import Finding, IdMapping, Project, RequirementProfile, ReviewAction, TradePartner, User, WorkArea
from app.seed import demo_dataset as ds
from app.services.audit.chain import append_event
from app.services.findings.lifecycle import apply_review
from app.services.ingestion.pipeline import commit_content
from app.services.readiness_engine.config_store import ensure_rule_versions
from app.services.readiness_engine.engine import run_assessment

log = logging.getLogger("buildsignal.seed")
SEED_DIR = BACKEND_DIR / "seed_data" / "generated"
DEMO_PREFIX = "[Demo seed] "


def seed_configuration(db: Session, ref: date) -> tuple[Project, bool]:
    project = db.execute(select(Project).where(Project.project_code == ds.PROJECT["project_code"])).scalar_one_or_none()
    created = project is None
    if created:
        p = ds.PROJECT
        project = Project(
            project_code=p["project_code"],
            name=p["name"],
            description=p["description"],
            location=p["location"],
            project_type=p["project_type"],
            status="ACTIVE",
            start_date=ref + timedelta(days=p["start_offset"]),
            planned_finish_date=ref + timedelta(days=p["finish_offset"]),
        )
        db.add(project)
        db.flush()
    for code, name, floor, zone in ds.WORK_AREAS:
        if not db.execute(
            select(WorkArea).where(WorkArea.project_id == project.id, WorkArea.area_code == code)
        ).first():
            db.add(WorkArea(project_id=project.id, area_code=code, name=name, floor=floor, zone=zone))
    for trade, (sub, mat, ins, own, tp, wa, notes) in ds.PROFILES.items():
        if not db.execute(
            select(RequirementProfile).where(
                RequirementProfile.project_id == project.id, RequirementProfile.trade_type == trade
            )
        ).first():
            db.add(
                RequirementProfile(
                    project_id=project.id,
                    trade_type=trade,
                    requires_submittal=sub,
                    requires_material=mat,
                    requires_inspection=ins,
                    requires_owner=own,
                    requires_trade_partner=tp,
                    requires_work_area=wa,
                    notes=notes,
                )
            )
    for rtype, system, ext, canon, note in ds.ID_MAPPINGS:
        if not db.execute(
            select(IdMapping).where(
                IdMapping.project_id == project.id,
                IdMapping.record_type == rtype,
                IdMapping.source_system == system,
                IdMapping.external_value == ext,
            )
        ).first():
            db.add(
                IdMapping(
                    project_id=project.id,
                    record_type=rtype,
                    source_system=system,
                    external_value=ext,
                    canonical_value=canon,
                    note=note,
                )
            )
    ensure_rule_versions(db)
    if created:
        append_event(
            db,
            actor="seed",
            action="PROJECT_CONFIGURED",
            entity_type="project",
            entity_id=project.id,
            payload={
                "project_code": project.project_code,
                "work_areas": len(ds.WORK_AREAS),
                "requirement_profiles": sorted(ds.PROFILES),
                "id_mappings": len(ds.ID_MAPPINGS),
            },
        )
    db.commit()
    return project, created


def seed_users(db: Session, project: Project) -> None:
    tps = {
        t.external_reference: t.id
        for t in db.execute(select(TradePartner).where(TradePartner.project_id == project.id)).scalars()
    }
    added = 0
    for name, email, role, company in ds.USERS:
        if not db.execute(select(User).where(User.email == email)).first():
            db.add(
                User(
                    display_name=name,
                    email=email,
                    role=role,
                    company_id=tps.get(company) if company else None,
                    active=True,
                )
            )
            added += 1
    if added:
        append_event(
            db,
            actor="seed",
            action="DEMO_USERS_CREATED",
            entity_type="project",
            entity_id=project.id,
            payload={"users_created": added, "note": "Fictional, simulated identities"},
        )
    db.commit()


def _user(db: Session, email: str) -> User:
    return db.execute(select(User).where(User.email == email)).scalar_one()


def _finding(db: Session, project: Project, activity_code: str, rule_code: str) -> Finding | None:
    from app.models import Activity

    act = db.execute(
        select(Activity).where(Activity.project_id == project.id, Activity.activity_code == activity_code)
    ).scalar_one_or_none()
    if act is None:
        return None
    return (
        db.execute(
            select(Finding).where(Finding.activity_id == act.id, Finding.rule_code == rule_code).order_by(Finding.id)
        )
        .scalars()
        .first()
    )


def seed_review_actions(db: Session, project: Project) -> int:
    already = db.execute(select(ReviewAction).where(ReviewAction.comment.like(DEMO_PREFIX + "%"))).first()
    if already:
        return 0
    super_ = _user(db, "m.ellery@example.com")
    jamal = _user(db, "j.reyes@example.com")
    lena = _user(db, "l.sorensen@example.com")
    hannah = _user(db, "h.cole@example.com")
    priya = _user(db, "p.natarajan@example.com")
    steps = [
        (
            "ACT-104",
            "RFI_BLOCKING_OPEN",
            super_,
            "ASSIGN",
            "Jamal to chase the structural engineer for the AHU-4 "
            "support response before Thursday's coordination meeting.",
            jamal,
        ),
        ("ACT-104", "RFI_BLOCKING_OPEN", jamal, "ACKNOWLEDGE", None, None),
        (
            "ACT-104",
            "SUBMITTAL_AWAITING_REVIEW",
            lena,
            "ADD_NOTE",
            "Reviewer indicated comments are expected early next week; flagged in submittal meeting.",
            None,
        ),
        (
            "ACT-104",
            "DELIVERY_LATE",
            super_,
            "ASSIGN",
            "Confirm revised AHU ship date with the supplier and whether the dunnage window can hold.",
            jamal,
        ),
        ("ACT-112", "SUBMITTAL_REJECTED", hannah, "ASSIGN", "Storefront resubmission owner.", lena),
        (
            "ACT-112",
            "SUBMITTAL_REJECTED",
            lena,
            "START_PROGRESS",
            "Trade partner is revising the head detail per "
            "RFI-041 response; resubmission expected within 5 working days.",
            None,
        ),
        ("ACT-118", "INSPECTION_FAILED", priya, "ASSIGN", "Coordinate correction list and re-inspection.", priya),
        (
            "ACT-125",
            "RFI_STATUS_CONFLICT",
            lena,
            "RESOLVE",
            "Confirmed with the fire protection engineer that "
            "RFI-047 is still open; the field coordination export will be corrected.",
            None,
        ),
        (
            "ACT-121",
            "INCONSISTENT_SOURCE_TIMESTAMPS",
            hannah,
            "DISMISS",
            "Known timezone offset in the field "
            "coordination export; RFI-040 closure confirmed directly with the architect.",
            None,
        ),
    ]
    count = 0
    for code, rule, user, action, comment, owner in steps:
        f = _finding(db, project, code, rule)
        if f is None:
            log.warning("Demo review step skipped: no %s finding on %s", rule, code)
            continue
        apply_review(
            db,
            f,
            action,
            user,
            (DEMO_PREFIX + comment) if comment else DEMO_PREFIX + "acknowledged",
            owner.id if owner else None,
        )
        count += 1
    db.commit()
    return count


def run_seed(
    db: Session, reference_date: date | None = None, files_dir: Path | None = None, store_files: bool = True
) -> dict:
    ref = reference_date or get_settings().demo_reference_date
    project, created = seed_configuration(db, ref)
    files = ds.write_files(ref, files_dir or SEED_DIR)
    summary: dict = {"project_id": project.id, "project_created": created, "imports": []}
    base = [f for f in files if f["phase"] == "base"]
    updates = [f for f in files if f["phase"] == "updates"]
    new_base = False
    for f in base:
        res = commit_content(
            db,
            project,
            f["record_type"],
            f["content"],
            f["filename"],
            actor="seed",
            source_system=f["source_system"],
            recalculate=False,
            store_file=store_files,
            reference_date=ref,
        )
        new_base |= not res.idempotent
        summary["imports"].append({"file": f["filename"], "idempotent": res.idempotent, "counts": res.counts})
        if f["record_type"] == "trade_partners":
            seed_users(db, project)
    seed_users(db, project)
    if new_base:
        # Users are created after trade partners, so owners resolve on this pass.
        from app.services.entity_resolution.resolver import resolve_project

        resolve_project(db, project.id)
        run_assessment(db, project.id, trigger="SEED_BASELINE", actor="seed", reference_date=ref)
        db.commit()
    for f in updates:
        res = commit_content(
            db,
            project,
            f["record_type"],
            f["content"],
            f["filename"],
            actor="seed",
            source_system=f["source_system"],
            recalculate=True,
            store_file=store_files,
            reference_date=ref,
        )
        summary["imports"].append({"file": f["filename"], "idempotent": res.idempotent, "counts": res.counts})
    summary["review_actions_created"] = seed_review_actions(db, project)
    return summary
