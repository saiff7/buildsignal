# BuildSignal

**Construction teams miss open RFIs, late submittals and slipped deliveries hiding behind a "ready" schedule. BuildSignal ingests those exports, links them to schedule activities and checks them with 52 versioned rules. Result: 71/71 evaluation scenarios pass with 0 false clears.**

[![CI](https://github.com/saiff7/buildsignal/actions/workflows/ci.yml/badge.svg)](https://github.com/saiff7/buildsignal/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-SQLAlchemy%202-009688)
![React + TypeScript](https://img.shields.io/badge/React-TypeScript-3178C6)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Construction Workfront Readiness & Data Integrity Platform** — an independent portfolio prototype.

> A schedule is a plan. BuildSignal checks the quality and relationships of the information supporting that plan.

> **Synthetic data only.** Every project, company, person and document in this repository is fictional. BuildSignal is not affiliated with, endorsed by or deployed at any contractor, and it does not use any company's internal data or systems.
>
> *Administrative coordination signal only. BuildSignal does not authorize construction work, establish safety, verify field conditions or replace professional judgment.*

---

## 1. What BuildSignal is

BuildSignal is a local-first operations intelligence application. It ingests records exported from the different systems a project team uses — schedule, RFI log, submittal log, procurement, logistics, QA/QC, project directory — normalizes them into one relational model, connects them to the planned activities they support, and runs deterministic, versioned rules to produce **evidence-backed findings** and an explainable **readiness classification** for each upcoming activity.

## 2. The problem it addresses

A lookahead schedule lists work, but whether that work is administratively ready depends on records that live elsewhere: an open RFI, a submittal still under review, a delivery that slipped, an inspection nobody booked, an activity with no owner. Those records come from different tools, use different identifiers, arrive at different times, and sometimes disagree. Checking them by hand is slow, and the dangerous failure is silent: **an activity looks ready because its missing records were never noticed.**

BuildSignal makes that check systematic, traceable and fail-closed.

## 3. Target users

| Persona | What they use BuildSignal for |
|---|---|
| Project Engineer | Inspect upcoming activities, verify supporting documents, chase outstanding dependencies |
| Assistant Superintendent | Consolidated picture of upcoming work and unresolved coordination items |
| Superintendent | Plain operational overview for planning meetings |
| Project Manager | Unresolved issues, responsibilities and possible schedule exposure |
| Business Systems Analyst | How data from different systems is normalized, connected, validated and monitored |
| Construction Operations Analyst | Trends, exceptions, reporting quality and evaluation results |

## 4. How it works

1. **Import** CSV, JSON or XLSX exports. Files are validated (extension allow-list, size, content signature), hashed (SHA-256), parsed, mapped column-by-column to a canonical schema, and **previewed** before anything is written.
2. **Normalize** dates, statuses, booleans and identifiers through explicit vocabularies. Unknown statuses either reject the row or become `UNKNOWN` — never a guessed value.
3. **Store with provenance.** Every accepted row becomes a `source_record` with its original values, file, row/JSON pointer, revision, timestamp and payload hash. Revisions are handled explicitly (NEW / UPDATE / UNCHANGED / CONFLICT / STALE); imports never silently overwrite.
4. **Resolve relationships** across systems: exact ID → documented project mapping → exact external reference. **No fuzzy matching**; ambiguous references are never linked.
5. **Assess readiness** with 52 deterministic, versioned rules (RFI, submittal, material, inspection, ownership, dependency, data-integrity, schedule). Every finding stores its rule code, rule version, inputs and **evidence quoted verbatim from the source files**.
6. **Classify** each activity: `BLOCKED > NEEDS_REVIEW > AT_RISK > READY`. Requirements come from per-trade **requirement profiles**; a missing record is a finding, never an implicit pass.
7. **Review** findings through a human workflow (assign, note, acknowledge, in progress, resolve, dismiss, reopen). Review never changes the classification — only source data or versioned rule configuration can.
8. **Audit** every import, assessment, rule change and review action in a SHA-256 hash chain.
9. **Optional local AI** (Ollama, `qwen3:8b`) extracts *unverified* candidates from field notes and explains findings in plain language, behind strict guardrails. Nothing depends on it.

## 5. Architecture

```
          ┌────────────────────────── React + TypeScript (Vite, Tailwind, TanStack Query, Recharts) ─────────────────────────┐
          │ Overview · Projects · Lookahead · Activity detail · Findings · Data Sources · Data Quality · Actions · Rules ·    │
          │ Evaluations · Audit & Operations · ROI · Documentation                                                           │
          └───────────────────────────────────────────────┬──────────────────────────────────────────────────────────────────┘
                                                          │ JSON over /api  (X-Demo-User = simulated identity)
┌─────────────────────────────────────────────────────────▼───────────────────────────────────────────────────────────────┐
│ FastAPI routers (thin)  →  services                                                                                      │
│  ingestion ─ parse/validate/map/classify revisions ─┐                                                                    │
│  normalization ─ dates, enums, lists                │→ source_files / source_records / declared_references             │
│  entity_resolution ─ exact → mapping → ext ref ─────┘→ link tables, unresolved_references                                │
│  readiness_engine ─ 52 versioned rules → findings + evidence → activity_assessments (history) → data_quality_snapshots  │
│  findings lifecycle ─ server-side permissions ─┐                                                                         │
│  audit chain  H_n = SHA256(H_{n-1} || canonical_event_n) ◄─ every import, run, rule change, review                       │
│  evaluation ─ 71 golden scenarios + seed ground truth     ai ─ local Ollama only, schema-validated, fail-closed          │
└─────────────────────────────────────────────────────────┬───────────────────────────────────────────────────────────────┘
                                                          │ SQLAlchemy 2 + Alembic
                                          SQLite (default)  ·  PostgreSQL (configurable URL)
```

Details: [docs/architecture.md](docs/architecture.md).

## 6. Technology stack

- **Backend:** Python 3.12, uv, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic 2, pandas (none on the hot path), OpenPyXL, python-multipart, httpx, Pytest, Ruff.
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query, Recharts, Lucide icons.
- **Storage:** SQLite by default; PostgreSQL via `BUILDSIGNAL_DATABASE_URL` (+ `uv sync --extra postgres`).
- **Optional AI:** Ollama on the loopback interface (`qwen3:8b` by default). No paid APIs, no remote inference, no telemetry.

## 7. Features

- Multi-format, multi-source ingestion with preview, explicit header mapping, row-level rejection reasons, SHA-256 idempotency, revision handling and transactional rollback.
- Downloadable CSV templates and a documented source-to-canonical mapping for all 8 import categories.
- Cross-system relationship resolution with match method and confidence recorded on every link, and an integration exception report.
- 52 deterministic rules, versioned configuration (with locked safety rules), per-trade requirement profiles.
- Explainable classification with preserved history: "why did this change since the last run?"
- Evidence table quoting exact source values, file, row, external ID, revision and hash.
- Human review workflow, action queues, and a review log; all server-side validated and audited.
- Seven independent data-quality dimensions with per-record-type breakdown, examples and trend.
- Tamper-evident audit chain with a verification endpoint and UI.
- Reproducible evaluation: 71 golden scenarios + seed ground truth, persisted with metrics.
- ROI scenario model with editable assumptions, sensitivity table and CSV export.
- Optional AI field-note extraction and finding explanation with guardrails.

## 8. Database model overview

Relational, normalized, with foreign keys, unique constraints, indexes and cascading deletes:
`projects`, `trade_partners`, `users`, `work_areas`, `requirement_profiles`, `id_mappings`, `activities`, `activity_dependencies`, `activity_rfis`, `activity_submittals`, `activity_materials`, `activity_inspections`, `rfis`, `submittals`, `materials`, `deliveries`, `inspections`, `source_files`, `source_records`, `import_batches`, `import_row_errors`, `declared_references`, `unresolved_references`, `findings`, `finding_evidence`, `review_actions`, `audit_events`, `rule_versions`, `assessment_runs`, `activity_assessments`, `data_quality_snapshots`, `evaluation_runs`, `ai_extractions`.

See [docs/domain_model.md](docs/domain_model.md) and [docs/data_dictionary.md](docs/data_dictionary.md).

## 9. Screenshots

Captured from the running application with Playwright (`CAPTURE=1 npx playwright test capture` against `make serve`) into [`docs/screenshots/`](docs/screenshots/):

![Overview](docs/screenshots/01_overview.png)
![ACT-104 activity detail](docs/screenshots/03_activity_ACT-104.png)

| Page | What it shows |
|---|---|
| Overview | Lookahead readiness, findings by category / company, DQ trend, recent imports and reviews |
| Lookahead | 3-week plan grouped by date / area / trade / company with readiness |
| Activity ACT-104 | "Why this classification", relationship map, linked records with provenance, history |
| Finding RFI-042 | Exact source evidence, rule version, review workflow, optional AI explanation |
| Data Sources → Import | Upload preview: column mapping, per-row outcome (NEW/UPDATE/CONFLICT…), rejections |
| Data Quality | Seven dimensions × record types; integration exceptions; ambiguous PO-4471 reference |
| Rules & Configuration | Rule catalogue, locked rules, versioned editor, requirement profiles |
| Evaluations | 71/71 scenarios, 0 false clears, per-case results |
| Audit & Operations | Chain verification, event payloads, assessment-run history |

## 10. Installation (macOS, Apple Silicon tested)

Prerequisites: [uv](https://docs.astral.sh/uv/) and Node.js 20+ with npm. uv installs Python 3.12 if needed.

```bash
make install     # uv sync (Python 3.12) + npm ci
make init        # Alembic migrations + default rule versions
make seed        # fictional Harbor Point Commercial Tower (idempotent)
make dev         # API on :8000 and UI on http://127.0.0.1:5173
```

Single process alternative (built UI served by the API): `make serve` → http://127.0.0.1:8000.
Docker (optional, not required): `docker compose up --build` → http://localhost:8080.
Azure (free App Service F1 plan, no paid services): `make azure-package` then `deploy/azure/deploy_f1.sh` — see [docs/deployment.md](docs/deployment.md).
Optional AI: `ollama pull qwen3:8b` with Ollama running locally.

## 11. Tests

```bash
make test        # 170 backend tests (pytest, no model needed) + frontend type-check and production build
make lint        # ruff check, ruff format --check, tsc
make e2e         # optional Playwright smoke tests (needs `make serve` and `npx playwright install chromium`)
```

## 12. Evaluation methodology

`make evaluate` loads each case into an isolated in-memory database **through the real ingestion pipeline**, runs the engine, and compares findings and classifications with hand-written expectations. It reports finding-level precision/recall/F1, per-rule metrics, classification accuracy, false clears, false positives, evidence coverage, referential-integrity recall and reproducibility, persists the run, and writes `backend/evaluation/results/*.json`. The seed dataset is compared with `backend/seed_data/ground_truth.json`. AI evaluation (`make evaluate-ai`) is separate. See [docs/evaluation_plan.md](docs/evaluation_plan.md).

Latest recorded result: **71/71 scenarios passed, 25/25 critical, 0 false clears, F1 1.0, evidence coverage 100%; seed ground truth exact match.** These are results on a synthetic golden set, not a claim of real-world accuracy.

## 13. Security boundaries

Read-only with respect to every external system; no writes to scheduling, project-management or document systems. Upload hardening, parameterized ORM queries, sanitized errors (no stack traces), CSV formula-injection protection, local-only CORS, loopback-only AI, simulated identity with server-side role checks. See [docs/security.md](docs/security.md) and [docs/threat_model.md](docs/threat_model.md).

## 14. Known limitations

No real authentication (simulated demo identities); no live integrations; synthetic data; hash chain is tamper-evident, not tamper-proof; the small AI golden set cannot estimate real-world accuracy. Full list: [docs/limitations.md](docs/limitations.md).

## 15. Demo

```bash
make reset-demo && make serve   # then open http://127.0.0.1:8000
```

Follow [docs/demo_script.md](docs/demo_script.md): Overview → Lookahead → ACT-104 (blocked by RFI-042, SUB-019 under review, DEL-007 late) → evidence → assign and track follow-up → audit verification → a READY activity (ACT-107) → data-quality exceptions → evaluations.

## 16. Synthetic-data disclaimer

All data is generated by `backend/app/seed/demo_dataset.py`. Company names carry "(fictional)", people use `example.com` addresses, and the site is a fictional Boston-area waterfront location. Do not upload real project information without organizational approval.

## License

[MIT](LICENSE). The demo data is synthetic and fictional.

## Documentation index

[Architecture](docs/architecture.md) · [Domain model](docs/domain_model.md) · [Data dictionary](docs/data_dictionary.md) · [Data ingestion](docs/data_ingestion.md) · [Readiness rules](docs/readiness_rules.md) · [Evaluation plan](docs/evaluation_plan.md) · [Security](docs/security.md) · [Threat model](docs/threat_model.md) · [Audit design](docs/audit_design.md) · [AI design](docs/ai_design.md) · [ROI model](docs/roi_model.md) · [Limitations](docs/limitations.md) · [Deployment](docs/deployment.md) · [Demo script](docs/demo_script.md) · [Interview talking points](docs/interview_talking_points.md) · [Implementation decisions](docs/implementation_decisions.md)
