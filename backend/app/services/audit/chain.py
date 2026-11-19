"""Append-only, hash-chained audit log.

    H_0 = GENESIS_HASH = SHA256("BUILDSIGNAL-AUDIT-GENESIS-V1")
    H_n = SHA256( H_(n-1) || canonical_event_n )

``||`` is plain string concatenation of the previous hex digest and the canonical JSON of the event
(sorted keys, compact separators, UTF-8). The canonical event contains the sequence number, actor,
action, entity type/id, payload and the creation timestamp (naive UTC, ISO-8601, microseconds).

The chain is tamper-*evident*, not tamper-proof: someone with write access to the database and the
ability to recompute every subsequent hash could rebuild a consistent chain. External anchoring (for
example publishing periodic head hashes elsewhere) would be required for independent assurance.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.hashing import canonical_json, sha256_hex
from app.database import utcnow
from app.models import AuditEvent

GENESIS_SEED = "BUILDSIGNAL-AUDIT-GENESIS-V1"
GENESIS_HASH = sha256_hex(GENESIS_SEED)


def _ts(value: datetime) -> str:
    return value.replace(tzinfo=None).isoformat(timespec="microseconds")


def canonical_event(
    sequence_number: int,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str | None,
    payload: Any,
    created_at: datetime,
) -> str:
    return canonical_json(
        {
            "sequence_number": sequence_number,
            "actor": actor,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "payload": payload,
            "created_at": _ts(created_at),
        }
    )


def compute_hash(previous_hash: str, canonical: str) -> str:
    return sha256_hex(previous_hash + canonical)


def append_event(
    db: Session,
    *,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str | int | None,
    payload: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append an event. Must be called inside the caller's transaction (committed with the change)."""
    last = db.execute(select(AuditEvent).order_by(AuditEvent.sequence_number.desc()).limit(1)).scalar_one_or_none()
    seq = (last.sequence_number + 1) if last else 1
    prev = last.event_hash if last else GENESIS_HASH
    created = utcnow()
    payload = json.loads(canonical_json(payload or {}))
    eid = None if entity_id is None else str(entity_id)
    canon = canonical_event(seq, actor, action, entity_type, eid, payload, created)
    event = AuditEvent(
        sequence_number=seq,
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=eid,
        event_payload=canonical_json(payload),
        previous_hash=prev,
        event_hash=compute_hash(prev, canon),
        created_at=created,
    )
    db.add(event)
    db.flush()
    return event


@dataclass
class ChainVerification:
    valid: bool
    events_checked: int
    head_hash: str
    genesis_hash: str = GENESIS_HASH
    problems: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "events_checked": self.events_checked,
            "head_hash": self.head_hash,
            "genesis_hash": self.genesis_hash,
            "problems": self.problems,
            "note": "Tamper-evident, not tamper-proof: a party able to rewrite the database and recompute "
            "all hashes could rebuild a consistent chain. External anchoring is required for "
            "independent assurance.",
        }


def verify_chain(db: Session) -> ChainVerification:
    events = db.execute(select(AuditEvent).order_by(AuditEvent.sequence_number)).scalars().all()
    problems: list[dict[str, Any]] = []
    prev = GENESIS_HASH
    expected_seq = 1
    for ev in events:
        if ev.sequence_number != expected_seq:
            problems.append(
                {
                    "sequence_number": ev.sequence_number,
                    "problem": "SEQUENCE_GAP",
                    "detail": f"Expected sequence {expected_seq}; events may have been deleted or reordered.",
                }
            )
            expected_seq = ev.sequence_number
        if ev.previous_hash != prev:
            problems.append(
                {
                    "sequence_number": ev.sequence_number,
                    "problem": "BROKEN_LINK",
                    "detail": "previous_hash does not match the prior event's hash.",
                }
            )
        try:
            payload = json.loads(ev.event_payload)
        except json.JSONDecodeError:
            problems.append(
                {
                    "sequence_number": ev.sequence_number,
                    "problem": "UNREADABLE_PAYLOAD",
                    "detail": "Stored payload is not valid JSON.",
                }
            )
            payload = None
        canon = canonical_event(
            ev.sequence_number, ev.actor, ev.action, ev.entity_type, ev.entity_id, payload, ev.created_at
        )
        if compute_hash(ev.previous_hash, canon) != ev.event_hash:
            problems.append(
                {
                    "sequence_number": ev.sequence_number,
                    "problem": "HASH_MISMATCH",
                    "detail": "Recomputed hash differs: event content or hash was modified.",
                }
            )
        prev = ev.event_hash
        expected_seq += 1
    return ChainVerification(valid=not problems, events_checked=len(events), head_hash=prev, problems=problems)
