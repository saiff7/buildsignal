"""Rule catalogue and versioned configuration."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.permissions import CONFIGURE_RULES, actor_label, require
from app.database import get_db
from app.models import Finding, Project, RuleVersion, User
from app.schemas.common import RuleConfigRequest
from app.services.readiness_engine.catalog import EFFECT_RANK, PRECEDENCE_TEXT, RULES
from app.services.readiness_engine.config_store import latest_versions, load_active_configs, update_rule_config
from app.services.readiness_engine.engine import run_assessment

router = APIRouter(prefix="/api/rules", tags=["rules"])


def _rule_out(code: str, cfg, counts: dict[str, int]) -> dict:
    rd = RULES[code]
    return {
        "code": code,
        "category": rd.category,
        "title": rd.title,
        "description": rd.description,
        "locked": rd.locked,
        "phase": rd.phase,
        "scope": rd.scope,
        "default_severity": rd.severity,
        "default_effect": rd.effect,
        "default_params": rd.params,
        "param_choices": rd.param_choices,
        "version": cfg.version,
        "enabled": cfg.enabled,
        "severity": cfg.severity,
        "effect": cfg.effect,
        "params": cfg.params,
        "active_findings": counts.get(code, 0),
    }


@router.get("", summary="Rule catalogue with active configuration versions")
def list_rules(db: Session = Depends(get_db)):
    configs = load_active_configs(db)
    db.commit()
    counts = dict(
        db.execute(
            select(Finding.rule_code, func.count())
            .where(Finding.condition_active.is_(True))
            .group_by(Finding.rule_code)
        ).all()
    )
    rules = sorted(
        (_rule_out(c, configs[c], counts) for c in RULES),
        key=lambda r: (r["category"], -EFFECT_RANK[r["effect"]], r["code"]),
    )
    return {
        "precedence": PRECEDENCE_TEXT,
        "rules": rules,
        "classification_statuses": {
            "BLOCKED": "An explicitly configured hard prerequisite is unresolved.",
            "NEEDS_REVIEW": "Important information is missing, ambiguous, conflicting or unverifiable.",
            "AT_RISK": "Records are identifiable, but warnings require attention.",
            "READY": "All configured administrative prerequisites are documented and no "
            "blocking, review or warning findings remain.",
        },
    }


@router.get("/{rule_code}", summary="Rule detail with full version history")
def get_rule(rule_code: str, db: Session = Depends(get_db)):
    if rule_code not in RULES:
        raise NotFoundError(f"Rule {rule_code} not found.")
    configs = load_active_configs(db)
    db.commit()
    versions = (
        db.execute(select(RuleVersion).where(RuleVersion.rule_code == rule_code).order_by(RuleVersion.version.desc()))
        .scalars()
        .all()
    )
    counts = dict(
        db.execute(
            select(Finding.rule_code, func.count())
            .where(Finding.condition_active.is_(True))
            .group_by(Finding.rule_code)
        ).all()
    )
    return {
        **_rule_out(rule_code, configs[rule_code], counts),
        "versions": [
            {
                "version": v.version,
                "configuration": json.loads(v.configuration_json),
                "enabled": v.enabled,
                "created_at": v.created_at.isoformat(),
                "created_by": v.created_by,
                "change_reason": v.change_reason,
            }
            for v in versions
        ],
    }


@router.post("/{rule_code}/configuration", summary="Create a new configuration version and recalculate all projects")
def configure_rule(
    rule_code: str,
    body: RuleConfigRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require(CONFIGURE_RULES)),
):
    rv = update_rule_config(
        db, rule_code, body.model_dump(exclude={"reason"}, exclude_none=True), actor_label(user), body.reason
    )
    runs = [
        run_assessment(db, p.id, trigger=f"RULE_CONFIG:{rule_code}:v{rv.version}", actor=actor_label(user)).id
        for p in db.execute(select(Project)).scalars()
    ]
    db.commit()
    latest = latest_versions(db)[rule_code]
    return {
        "rule_code": rule_code,
        "version": latest.version,
        "configuration": json.loads(latest.configuration_json),
        "assessment_run_ids": runs,
    }
