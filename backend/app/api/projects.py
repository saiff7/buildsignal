"""Projects, demo users and requirement profiles."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import project_or_404
from app.core.exceptions import ConflictError, NotFoundError
from app.core.permissions import CONFIGURE_RULES, CREATE_PROJECT, ROLE_LABELS, ROLE_PERMISSIONS, actor_label, require
from app.database import get_db
from app.models import (
    Activity,
    Finding,
    IdMapping,
    Project,
    RequirementProfile,
    SourceFile,
    TradePartner,
    User,
    WorkArea,
)
from app.schemas.common import ProjectCreate, ProjectOut, RequirementProfileRequest
from app.services.audit.chain import append_event
from app.services.readiness_engine.engine import run_assessment

router = APIRouter(prefix="/api", tags=["projects"])


def _project_out(db: Session, p: Project) -> ProjectOut:
    out = ProjectOut.model_validate(p)
    out.total_activities = db.execute(
        select(func.count()).select_from(Activity).where(Activity.project_id == p.id)
    ).scalar()
    out.open_findings = db.execute(
        select(func.count())
        .select_from(Finding)
        .where(
            Finding.project_id == p.id,
            Finding.condition_active.is_(True),
            Finding.status.in_(("OPEN", "ACKNOWLEDGED", "IN_PROGRESS", "REOPENED")),
        )
    ).scalar()
    out.last_import_at = db.execute(
        select(func.max(SourceFile.imported_at)).where(SourceFile.project_id == p.id)
    ).scalar()
    return out


@router.get("/projects", response_model=list[ProjectOut], summary="List projects with activity and finding counts")
def list_projects(db: Session = Depends(get_db)):
    return [_project_out(db, p) for p in db.execute(select(Project).order_by(Project.project_code)).scalars()]


@router.get("/projects/{project_id}", summary="Project detail with configuration")
def get_project(project_id: int, db: Session = Depends(get_db)):
    p = project_or_404(db, project_id)
    tps = (
        db.execute(
            select(TradePartner).where(TradePartner.project_id == p.id).order_by(TradePartner.external_reference)
        )
        .scalars()
        .all()
    )
    tp_ids = {t.id for t in tps}
    tp_counts = dict(
        db.execute(
            select(Activity.trade_partner_id, func.count())
            .where(Activity.project_id == p.id)
            .group_by(Activity.trade_partner_id)
        ).all()
    )
    return {
        "project": _project_out(db, p).model_dump(),
        "work_areas": [
            {"id": w.id, "area_code": w.area_code, "name": w.name, "floor": w.floor, "zone": w.zone}
            for w in db.execute(
                select(WorkArea).where(WorkArea.project_id == p.id).order_by(WorkArea.area_code)
            ).scalars()
        ],
        "trade_partners": [
            {
                "id": t.id,
                "code": t.external_reference,
                "company_name": t.company_name,
                "trade_type": t.trade_type,
                "status": t.status,
                "activities": tp_counts.get(t.id, 0),
            }
            for t in tps
        ],
        "users": [
            {
                "id": u.id,
                "display_name": u.display_name,
                "email": u.email,
                "role": u.role,
                "role_label": ROLE_LABELS.get(u.role, u.role),
                "active": u.active,
            }
            for u in db.execute(select(User).order_by(User.id)).scalars()
            if u.company_id is None or u.company_id in tp_ids
        ],
        "requirement_profiles": list_profiles(project_id, db),
        "id_mappings": [
            {
                "id": m.id,
                "record_type": m.record_type,
                "source_system": m.source_system,
                "external_value": m.external_value,
                "canonical_value": m.canonical_value,
                "note": m.note,
            }
            for m in db.execute(select(IdMapping).where(IdMapping.project_id == p.id)).scalars()
        ],
    }


@router.post("/projects", response_model=ProjectOut, status_code=201, summary="Create a project")
def create_project(body: ProjectCreate, db: Session = Depends(get_db), user: User = Depends(require(CREATE_PROJECT))):
    if db.execute(select(Project).where(Project.project_code == body.project_code)).first():
        raise ConflictError(f"Project code {body.project_code} already exists.")
    p = Project(**body.model_dump(), status="ACTIVE")
    db.add(p)
    db.flush()
    append_event(
        db,
        actor=actor_label(user),
        action="PROJECT_CREATED",
        entity_type="project",
        entity_id=p.id,
        payload={"project_code": p.project_code, "name": p.name},
    )
    db.commit()
    return _project_out(db, p)


@router.get("/users", summary="Fictional demo users (simulated identities, not authentication)")
def list_users(db: Session = Depends(get_db)):
    return [
        {
            "id": u.id,
            "display_name": u.display_name,
            "email": u.email,
            "role": u.role,
            "role_label": ROLE_LABELS.get(u.role, u.role),
            "permissions": sorted(ROLE_PERMISSIONS.get(u.role, set())),
            "active": u.active,
        }
        for u in db.execute(select(User).order_by(User.id)).scalars()
    ]


@router.get("/projects/{project_id}/requirement-profiles", summary="Requirement profiles by trade")
def list_profiles(project_id: int, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    return [
        {
            "trade_type": r.trade_type,
            "requires_submittal": r.requires_submittal,
            "requires_material": r.requires_material,
            "requires_inspection": r.requires_inspection,
            "requires_owner": r.requires_owner,
            "requires_trade_partner": r.requires_trade_partner,
            "requires_work_area": r.requires_work_area,
            "notes": r.notes,
            "version": r.version,
            "updated_by": r.updated_by,
            "updated_at": r.updated_at.isoformat(),
        }
        for r in db.execute(
            select(RequirementProfile)
            .where(RequirementProfile.project_id == project_id)
            .order_by(RequirementProfile.trade_type)
        ).scalars()
    ]


@router.put(
    "/projects/{project_id}/requirement-profiles/{trade_type}", summary="Create or update a requirement profile"
)
def upsert_profile(
    project_id: int,
    trade_type: str,
    body: RequirementProfileRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require(CONFIGURE_RULES)),
):
    project_or_404(db, project_id)
    trade = trade_type.strip().upper()
    if not trade.replace("_", "").isalnum():
        raise NotFoundError("Invalid trade type.")
    prof = db.execute(
        select(RequirementProfile).where(
            RequirementProfile.project_id == project_id, RequirementProfile.trade_type == trade
        )
    ).scalar_one_or_none()
    before = None
    fields = body.model_dump(exclude={"reason"})
    if prof is None:
        prof = RequirementProfile(
            project_id=project_id, trade_type=trade, version=1, updated_by=actor_label(user), **fields
        )
        db.add(prof)
    else:
        before = {k: getattr(prof, k) for k in fields}
        for k, v in fields.items():
            setattr(prof, k, v)
        prof.version += 1
        prof.updated_by = actor_label(user)
    db.flush()
    append_event(
        db,
        actor=actor_label(user),
        action="REQUIREMENT_PROFILE_CHANGED",
        entity_type="requirement_profile",
        entity_id=f"{project_id}:{trade}",
        payload={"before": before, "after": fields, "version": prof.version, "reason": body.reason},
    )
    run = run_assessment(db, project_id, trigger=f"PROFILE_CHANGE:{trade}", actor=actor_label(user))
    db.commit()
    return {"trade_type": trade, "version": prof.version, "assessment_run_id": run.id}
