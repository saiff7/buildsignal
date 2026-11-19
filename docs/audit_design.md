# Audit design

## Events

Every state-changing operation appends an event in the **same database transaction** as the change it records:

| Action | Recorded when |
|---|---|
| `PROJECT_CONFIGURED`, `PROJECT_CREATED`, `DEMO_USERS_CREATED` | Seed / project creation |
| `IMPORT_COMMITTED` | An import commits (file SHA-256, category, system, outcome counts, batch) |
| `ASSESSMENT_RUN` | The engine runs (trigger, rule-set hash, classifications, created / cleared / reopened findings, system status changes) |
| `RULE_CONFIG_CHANGED` | A rule configuration version is created (previous and new configuration, reason) |
| `REQUIREMENT_PROFILE_CHANGED` | A requirement profile is created or changed (before/after, reason) |
| `FINDING_REVIEW` | Any human review action (action, from/to status, owner, whether a comment was given) |
| `AI_EXTRACTION_CREATED`, `AI_EXTRACTION_REVIEWED`, `AI_EXPLANATION_GENERATED` | AI use and human decisions on AI output |
| `EVALUATION_RUN` | An evaluation is persisted (suite, dataset, counts, SHA-256 of the results) |

Review comments themselves are stored in `review_actions`; the audit payload records that a comment exists rather than duplicating free text.

## Hash chain

```
GENESIS_HASH = SHA256("BUILDSIGNAL-AUDIT-GENESIS-V1")
             = 1122b1a3ba26a0a00751b0f3914e6bed8c007aa8ebd69a8bb2365c639ac405e7
canonical_event_n = canonical JSON of {sequence_number, actor, action, entity_type, entity_id, payload, created_at}
H_n = SHA256( H_(n-1) || canonical_event_n )        (|| = string concatenation of hex digest and JSON)
```

Canonical JSON: keys sorted, separators `,` and `:` with no whitespace, UTF-8 (not ASCII-escaped), `created_at` as naive-UTC ISO-8601 with microseconds. Each row stores `sequence_number` (unique), `previous_hash` and `event_hash`.

## Verification

`GET /api/audit/verify`, `make verify-audit`, and the *Audit & Operations* page recompute every hash from the genesis and report:

- `SEQUENCE_GAP`: a missing sequence number (deleted event, or reordering).
- `BROKEN_LINK`: `previous_hash` does not equal the prior event's hash.
- `HASH_MISMATCH`: the recomputed hash differs, so content or hash was modified.
- `UNREADABLE_PAYLOAD`: the stored payload is not valid JSON.

Tests cover a valid chain, a modified payload, a deleted event, an overwritten hash and reordered events (`tests/test_evidence_review_audit.py`).

## What this does and does not guarantee

The chain is **tamper-evident, not immutable**. Edits, deletions and reordering are detectable *unless* the attacker can also rewrite every subsequent event and recompute all hashes — which anyone with write access to the local database file can do. Stronger, independent assurance would need external anchoring: periodically publishing the head hash to a separate system, write-once storage, or a signed timestamping service. BuildSignal makes no certification claims.
