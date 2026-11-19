"""Human review workflow for findings.

Workflow status records administrative follow-up. It never changes an activity's readiness
classification and never erases a finding: classification changes only when source data or versioned
rule configuration changes. Every action is validated server-side and written to the audit chain.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exceptions import ValidationFailedError
from app.core.permissions import REVIEW, actor_label, ensure_permission
from app.database import utcnow
from app.models import Finding, ReviewAction, User
from app.services.audit.chain import append_event

STATUSES = ("OPEN", "ACKNOWLEDGED", "IN_PROGRESS", "RESOLVED", "DISMISSED", "REOPENED")

TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"ACKNOWLEDGED", "IN_PROGRESS", "RESOLVED", "DISMISSED"},
    "ACKNOWLEDGED": {"IN_PROGRESS", "RESOLVED", "DISMISSED"},
    "IN_PROGRESS": {"RESOLVED", "DISMISSED"},
    "REOPENED": {"ACKNOWLEDGED", "IN_PROGRESS", "RESOLVED", "DISMISSED"},
    "RESOLVED": {"REOPENED"},
    "DISMISSED": {"REOPENED"},
}

ACTION_TARGET = {
    "ACKNOWLEDGE": "ACKNOWLEDGED",
    "START_PROGRESS": "IN_PROGRESS",
    "RESOLVE": "RESOLVED",
    "DISMISS": "DISMISSED",
    "REOPEN": "REOPENED",
}
ACTIONS = (*ACTION_TARGET.keys(), "ADD_NOTE", "ASSIGN")
COMMENT_REQUIRED = {"RESOLVE": 10, "DISMISS": 10, "REOPEN": 5, "ADD_NOTE": 1}


def apply_review(
    db: Session,
    finding: Finding,
    action: str,
    user: User | None,
    comment: str | None = None,
    assigned_owner_id: int | None = None,
) -> ReviewAction:
    reviewer = ensure_permission(user, REVIEW)
    action = (action or "").upper()
    if action not in ACTIONS:
        raise ValidationFailedError(f"Unknown review action '{action}'. Allowed: {', '.join(ACTIONS)}.")
    comment = (comment or "").strip() or None
    min_len = COMMENT_REQUIRED.get(action)
    if min_len and (not comment or len(comment) < min_len):
        raise ValidationFailedError(
            f"{action} requires a comment of at least {min_len} characters (documented disposition or reason).",
            code="comment_required",
        )
    if comment and len(comment) > 4000:
        raise ValidationFailedError("Comment is limited to 4000 characters.")

    from_status = finding.status
    to_status = from_status
    if action in ACTION_TARGET:
        to_status = ACTION_TARGET[action]
        if to_status not in TRANSITIONS.get(from_status, set()):
            raise ValidationFailedError(
                f"Cannot move a finding from {from_status} to {to_status}.", code="invalid_transition"
            )
    if action == "ASSIGN":
        if assigned_owner_id is None:
            raise ValidationFailedError("ASSIGN requires an owner.")
        owner = db.get(User, assigned_owner_id)
        if owner is None or not owner.active:
            raise ValidationFailedError("The selected owner is not an active project user.")
        finding.assigned_owner_id = owner.id
    now = utcnow()
    finding.status = to_status
    if to_status == "RESOLVED":
        finding.resolution_timestamp = now
    if to_status == "REOPENED":
        finding.resolution_timestamp = None
    if finding.first_reviewed_at is None:
        finding.first_reviewed_at = now
    ra = ReviewAction(
        finding_id=finding.id,
        action_type=action,
        reviewer_id=reviewer.id,
        actor=actor_label(reviewer),
        from_status=from_status,
        to_status=to_status,
        comment=comment,
        assigned_owner_id=finding.assigned_owner_id if action == "ASSIGN" else None,
        created_at=now,
    )
    db.add(ra)
    db.flush()
    append_event(
        db,
        actor=actor_label(reviewer),
        action="FINDING_REVIEW",
        entity_type="finding",
        entity_id=finding.id,
        payload={
            "review_action_id": ra.id,
            "action": action,
            "from_status": from_status,
            "to_status": to_status,
            "assigned_owner_id": ra.assigned_owner_id,
            "comment_present": comment is not None,
            "rule_code": finding.rule_code,
            "condition_active": finding.condition_active,
        },
    )
    return ra
