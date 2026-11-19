"""Versioned rule configuration. Every change creates a new immutable version and an audit event."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationFailedError
from app.core.hashing import canonical_json, sha256_hex
from app.models import RuleVersion
from app.services.audit.chain import append_event
from app.services.readiness_engine import rules as _rules  # noqa: F401  (registers rules)
from app.services.readiness_engine.catalog import EFFECT_RANK, EFFECTS, RULES, SEVERITIES
from app.services.readiness_engine.context import RuleConfig


def ensure_rule_versions(db: Session) -> int:
    existing = set(db.execute(select(RuleVersion.rule_code).distinct()).scalars())
    created = 0
    for code, rd in RULES.items():
        if code not in existing:
            db.add(
                RuleVersion(
                    rule_code=code,
                    version=1,
                    configuration_json=canonical_json(rd.default_config()),
                    enabled=True,
                    created_by="system",
                    change_reason="Initial default configuration",
                )
            )
            created += 1
    if created:
        db.flush()
    return created


def latest_versions(db: Session) -> dict[str, RuleVersion]:
    sub = (
        select(RuleVersion.rule_code, func.max(RuleVersion.version).label("v"))
        .group_by(RuleVersion.rule_code)
        .subquery()
    )
    rows = db.execute(
        select(RuleVersion).join(sub, (RuleVersion.rule_code == sub.c.rule_code) & (RuleVersion.version == sub.c.v))
    ).scalars()
    return {r.rule_code: r for r in rows}


def load_active_configs(db: Session) -> dict[str, RuleConfig]:
    ensure_rule_versions(db)
    out: dict[str, RuleConfig] = {}
    for code, rv in latest_versions(db).items():
        if code not in RULES:
            continue
        cfg = json.loads(rv.configuration_json)
        params = {**RULES[code].params, **cfg.get("params", {})}
        out[code] = RuleConfig(
            code,
            rv.version,
            bool(cfg.get("enabled", True)),
            cfg.get("severity", RULES[code].severity),
            cfg.get("effect", RULES[code].effect),
            params,
        )
    return out


def rule_set_fingerprint(configs: dict[str, RuleConfig]) -> tuple[str, dict[str, int]]:
    versions = {c: cfg.version for c, cfg in sorted(configs.items())}
    return sha256_hex(canonical_json(versions)), versions


def validate_change(code: str, current: dict[str, Any], change: dict[str, Any]) -> dict[str, Any]:
    rd = RULES[code]
    new = {
        "enabled": current.get("enabled", True),
        "severity": current.get("severity", rd.severity),
        "effect": current.get("effect", rd.effect),
        "params": {**rd.params, **current.get("params", {})},
    }
    if "enabled" in change and change["enabled"] is not None:
        if rd.locked and change["enabled"] is False:
            raise ValidationFailedError(f"{code} is a locked safety rule and cannot be disabled.", code="locked_rule")
        new["enabled"] = bool(change["enabled"])
    if change.get("severity") is not None:
        if change["severity"] not in SEVERITIES:
            raise ValidationFailedError(f"Severity must be one of {', '.join(SEVERITIES)}.")
        new["severity"] = change["severity"]
    if change.get("effect") is not None:
        if change["effect"] not in EFFECTS:
            raise ValidationFailedError(f"Effect must be one of {', '.join(EFFECTS)}.")
        if rd.locked and EFFECT_RANK[change["effect"]] < EFFECT_RANK[rd.effect]:
            raise ValidationFailedError(
                f"{code} is a locked safety rule; its classification effect cannot be lowered below {rd.effect}.",
                code="locked_rule",
            )
        new["effect"] = change["effect"]
    for key, value in (change.get("params") or {}).items():
        if key not in rd.params:
            raise ValidationFailedError(f"Unknown parameter '{key}' for {code}.")
        default = rd.params[key]
        int_ok = isinstance(default, int) and isinstance(value, int) and not isinstance(value, bool)
        if (isinstance(default, bool) or not isinstance(value, type(default))) and not int_ok:
            raise ValidationFailedError(f"Parameter '{key}' must be of type {type(default).__name__}.")
        if isinstance(default, int) and not (0 <= value <= 365):
            raise ValidationFailedError(f"Parameter '{key}' must be between 0 and 365.")
        if isinstance(default, list):
            if not all(isinstance(v, str) and v.strip() for v in value) or not value:
                raise ValidationFailedError(f"Parameter '{key}' must be a non-empty list of status codes.")
            value = [v.strip().upper() for v in value]
        if key in rd.param_choices and value not in rd.param_choices[key]:
            raise ValidationFailedError(f"Parameter '{key}' must be one of {', '.join(rd.param_choices[key])}.")
        new["params"][key] = value
    return new


def update_rule_config(db: Session, code: str, change: dict[str, Any], actor: str, reason: str) -> RuleVersion:
    if code not in RULES:
        raise NotFoundError(f"Rule {code} not found.")
    ensure_rule_versions(db)
    current_rv = latest_versions(db)[code]
    current = json.loads(current_rv.configuration_json)
    new = validate_change(code, current, change)
    if canonical_json(new) == canonical_json(
        {**current, "params": {**RULES[code].params, **current.get("params", {})}}
    ):
        raise ValidationFailedError(
            "The submitted configuration is identical to the current version.", code="no_change"
        )
    rv = RuleVersion(
        rule_code=code,
        version=current_rv.version + 1,
        configuration_json=canonical_json(new),
        enabled=new["enabled"],
        created_by=actor,
        change_reason=reason,
    )
    db.add(rv)
    db.flush()
    append_event(
        db,
        actor=actor,
        action="RULE_CONFIG_CHANGED",
        entity_type="rule",
        entity_id=code,
        payload={
            "from_version": current_rv.version,
            "to_version": rv.version,
            "previous": current,
            "new": new,
            "reason": reason,
        },
    )
    return rv
