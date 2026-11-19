"""Simulated identity and server-side permission checks.

BuildSignal's demo has no real authentication. The client selects a fictional demo user and sends its id
in the ``X-Demo-User`` header. This is a *simulated identity* for demonstrating role-based controls; it
must not be mistaken for authentication. All permission decisions are enforced here on the server.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.exceptions import PermissionDeniedError
from app.database import get_db
from app.models import User

REVIEW = "findings.review"
CONFIGURE_RULES = "rules.configure"
IMPORT = "imports.commit"
CREATE_PROJECT = "projects.create"
RUN_EVALUATION = "evaluations.run"
REVIEW_AI = "ai.review"
USE_AI = "ai.use"

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "PROJECT_MANAGER": {REVIEW, CONFIGURE_RULES, IMPORT, CREATE_PROJECT, RUN_EVALUATION, REVIEW_AI, USE_AI},
    "SUPERINTENDENT": {REVIEW, REVIEW_AI, USE_AI},
    "ASSISTANT_SUPERINTENDENT": {REVIEW, IMPORT, REVIEW_AI, USE_AI},
    "PROJECT_ENGINEER": {REVIEW, IMPORT, REVIEW_AI, USE_AI},
    "BUSINESS_SYSTEMS_ANALYST": {CONFIGURE_RULES, IMPORT, CREATE_PROJECT, RUN_EVALUATION, USE_AI},
    "OPERATIONS_ANALYST": {RUN_EVALUATION, USE_AI},
    "TRADE_FOREMAN": set(),
}

ROLE_LABELS = {
    "PROJECT_MANAGER": "Project Manager",
    "SUPERINTENDENT": "Superintendent",
    "ASSISTANT_SUPERINTENDENT": "Assistant Superintendent",
    "PROJECT_ENGINEER": "Project Engineer",
    "BUSINESS_SYSTEMS_ANALYST": "Business Systems Analyst",
    "OPERATIONS_ANALYST": "Construction Operations Analyst",
    "TRADE_FOREMAN": "Trade Foreman (read-only)",
}


def has_permission(user: User | None, permission: str) -> bool:
    return bool(user and user.active and permission in ROLE_PERMISSIONS.get(user.role, set()))


def ensure_permission(user: User | None, permission: str) -> User:
    if user is None:
        raise PermissionDeniedError("Select a simulated demo user before performing this action.")
    if not has_permission(user, permission):
        allowed = sorted(ROLE_LABELS[r] for r, perms in ROLE_PERMISSIONS.items() if permission in perms)
        raise PermissionDeniedError(
            f"{ROLE_LABELS.get(user.role, user.role)} cannot perform '{permission}'. "
            f"Allowed roles: {', '.join(allowed)}."
        )
    return user


def current_user(
    x_demo_user: str | None = Header(default=None, alias="X-Demo-User"), db: Session = Depends(get_db)
) -> User | None:
    if not x_demo_user:
        return None
    try:
        uid = int(x_demo_user)
    except ValueError:
        raise PermissionDeniedError("Invalid X-Demo-User header.") from None
    user = db.get(User, uid)
    if user is None or not user.active:
        raise PermissionDeniedError("Unknown or inactive simulated user.")
    return user


def require(permission: str) -> Callable[..., User]:
    def _dep(user: User | None = Depends(current_user)) -> User:
        return ensure_permission(user, permission)

    return _dep


def actor_label(user: User | None) -> str:
    return f"user:{user.id}:{user.display_name}" if user else "anonymous"
