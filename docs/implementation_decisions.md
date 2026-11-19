# Implementation decisions

| Decision | Choice | Why | Trade-off |
|---|---|---|---|
| Readiness logic | Deterministic Python rules, no LLM | Reproducible, testable, explainable | Rules must be written and maintained explicitly |
| Classification precedence | Effect-based (BLOCKING > REVIEW > WARNING), separate from severity | Severity prioritises work; effect decides classification; both configurable | Two dimensions to explain |
| Missing data | Requirement profiles per trade; missing profile = review | "No requirements configured" must never look like "ready" | Profiles need curation |
| Human workflow vs classification | Workflow never changes classification; resolved-but-present findings reopen | Prevents "clicking findings away" | Dismissed findings still affect classification until data or config changes |
| Locked rules | 18 rules cannot be disabled or downgraded | Configuration cannot create false clears | Less flexibility for edge-case projects |
| Canonical vs history | Canonical tables hold the current version; every version kept in `source_records` | Simple queries plus full provenance and conflict detection | Extra storage |
| Revision policy | NEW / UPDATE / UNCHANGED / CONFLICT / STALE | Imports never silently overwrite | A higher (possibly wrong) revision is trusted |
| Relationships | Stored as declared references, rebuilt by the resolver each import | Import-order independence; explainable links | Full rebuild per import (fine at project scale) |
| Matching | Exact ID → documented mapping → exact external ref; no fuzzy matching | Reliability over recall; ambiguity surfaced | Some legitimate links need a documented mapping |
| Finding identity | Fingerprint of project, rule, activity and subject | Stable across runs, so workflow history persists | Subject keys must be designed per rule |
| Evidence | Quote raw source values; explicit `MISSING_PROVENANCE` | Never present normalised or AI text as evidence | Raw payloads stored per record |
| Reference date | Fixed, configurable (2026-11-16) | Reproducible demo and tests | Must be set to today for live use |
| Timestamps | Naive UTC everywhere | Identical behaviour on SQLite and PostgreSQL | Callers must not pass local times |
| Database | SQLite default, SQLAlchemy 2 + Alembic, portable types | Zero-setup locally; PostgreSQL via URL | PostgreSQL untested here |
| Identity | Simulated users with server-side role checks | Demonstrates authorisation without fake auth | Not secure for multi-user use |
| Audit | SHA-256 hash chain in the same transaction as the change | Tamper evidence with no extra infrastructure | Not tamper-proof without anchoring |
| Seed | Generate realistic multi-system files and import them through the pipeline | Genuine provenance; exercises ingestion | Seed is slower than direct inserts (about 1 s) |
| Determinism of XLSX seed files | Fixed zip entry times and core-properties dates | SHA-256 idempotency | Small custom post-processing step |
| Evaluation | Isolated in-memory DB per scenario, real pipeline, hand-written expectations | Tests the system end-to-end, not mocks | Scenarios and rules share an author |
| AI output | Strict JSON schema + Pydantic + source verification + human acceptance | Fail-closed; model cannot omit or invent unchecked | Schema-constrained decoding is slower |
| Frontend | React, TanStack Query, Tailwind 4, Recharts; no hard-coded metrics | Every number traceable to an API call | Single bundle (no code-splitting yet) |
| Charts | Fixed categorical order, status colours with labels, table view where contrast is low | Accessible, honest charts | — |
| Single-process mode | FastAPI can serve `frontend/dist` | Simple deployment and demo | Optional; off by default |
| Dependency rules | Finish-to-start evaluated; loops detected over all ties | Covers the common case clearly | No CPM / float analysis |
| Docs generation | Data dictionary and rule catalogue generated from code | Docs cannot drift from implementation | Generated sections must be re-run after changes |
