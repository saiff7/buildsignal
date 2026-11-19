# Security

BuildSignal is a local demonstration with synthetic data. The controls below are implemented and tested; they are not a certification and do not make the prototype production-ready (see [limitations.md](limitations.md)).

## Boundaries

- **Read-only toward external systems.** BuildSignal imports exported files. It never writes to scheduling, project-management, document-management or procurement systems, sends no messages, approves nothing, orders nothing.
- **Decision support only.** Readiness is an administrative signal. The disclaimer appears on every screen that shows readiness.
- **Synthetic data.** The UI warns that real project information must not be uploaded without organisational approval.

## Implemented controls

| Area | Control | Where |
|---|---|---|
| Upload | Extension allow-list (csv, json, xlsx); configurable size cap; content-signature checks (OOXML zip structure, macro workbooks rejected, UTF-8 / no NUL for text) | `services/ingestion/parsers.py` |
| Upload | Server-generated stored filenames (UUID); client filename reduced to a display basename; storage under `backend/data/uploads`, outside any public web directory; staged previews verified by SHA-256 before commit | `pipeline.py` |
| Upload | Files are never executed; XLSX opened read-only with cached values (formulas not evaluated); row cap | `parsers.py` |
| Upload | Malformed files produce sanitised 422 errors; invalid raw values are not stored or logged | `parsers.py`, `pipeline.py` |
| Database | SQLAlchemy ORM / parameterised queries only; FK, unique and check constraints | `models/` |
| API | Pydantic request validation with bounds; validation errors never echo submitted values | `schemas/`, `core/exceptions.py` |
| API | Generic 500 responses with no stack traces; details only in server logs | `core/exceptions.py` |
| API | CORS restricted to configured local origins, limited methods/headers | `main.py` |
| Identity | Simulated demo identity (`X-Demo-User`) with **server-side** role permissions for review, imports, rule configuration, project creation, evaluations and AI review; the React UI only mirrors them | `core/permissions.py` |
| Integrity | Hash-chained audit log for imports, assessments, rule/profile changes, reviews, AI use and evaluations | `services/audit/chain.py` |
| Rules | Locked safety rules cannot be disabled or downgraded; every change versioned with a reason | `config_store.py` |
| Exports | CSV formula-injection neutralisation (`=`, `+`, `-`, `@`, tab, CR prefixed with `'`) | `services/reporting/exports.py` |
| AI | Loopback-only Ollama host validation; no tools; JSON-schema constrained output + Pydantic validation; quote, ID and date verification; injection heuristics; timeouts, bounded retries and token cap; fail-closed to manual review / template | `services/ai/` |
| Secrets | None required. `.env` is git-ignored; `.env.example` documents settings | repo root |
| Logging | Identifiers, counts and short hashes only; no file contents, request bodies or personal data | `core/logging.py`, `pipeline.py` |
| Static UI (optional) | Path traversal guarded with `is_relative_to` on the dist directory | `main.py` |
| Docs endpoint | Slugs restricted to alphanumerics/underscore and resolved inside the repository | `api/operations.py` |

## Tests that cover security behaviour

`tests/test_ingestion.py` (allow-list, signatures, size limit, path traversal, server-generated names, rollback, no raw values persisted) · `tests/test_api.py` (403 without/insufficient role, 422 sanitisation, no stack traces, locked-rule refusal) · `tests/test_evidence_review_audit.py` (server-side review permissions, chain tamper detection) · `tests/test_ai_and_misc.py` (non-loopback hosts rejected, injection flagged, guardrail fallbacks, CSV sanitisation).

See [threat_model.md](threat_model.md) for risks and residual limitations.
