# Architecture

BuildSignal is a two-tier, local-first application: a FastAPI backend that owns all business logic and data, and a React single-page application that only renders API responses. There are no hard-coded metrics in the frontend.

## Layers

```
frontend/src
  pages/            one component per route (Overview … Documentation)
  components/       ui primitives, layout, charts (Recharts), evidence/provenance, review panel
  services/api.ts   typed fetch client; sends X-Demo-User (simulated identity)
  app/AppContext    selected project, simulated user, system info

backend/app
  main.py           application factory: CORS, sanitised exception handlers, routers, optional static UI
  config.py         pydantic-settings (env / .env), fixed demo reference date
  database.py       engine/session factory, naming conventions, naive-UTC timestamps
  models/           SQLAlchemy 2 declarative models (relational, FKs, constraints, indexes)
  schemas/          Pydantic request/response models
  api/              thin routers: validate → call a service → serialise
  core/             permissions (simulated identity + server-side role checks), errors, hashing, logging
  services/
    ingestion/          file validation, parsing (CSV/JSON/XLSX), header mapping, revision classification, commit
    normalization/      date / timestamp / boolean / number / list / enum normalisers
    entity_resolution/  declared references → links and foreign keys (exact → mapping → external ref)
    readiness_engine/   rule catalogue, context snapshot, 52 rules, engine, versioned rule configuration
    evidence/           evidence construction (verbatim source values)
    findings/           human review workflow (transitions, comments, permissions, audit)
    data_quality/       seven independent dimensions
    audit/              hash chain append + verification
    analytics/          metrics computed from the database
    reporting/          CSV export (formula-injection safe) and ROI model
    evaluation/         golden scenarios, runner, AI evaluation
    ai/                 local Ollama provider and guarded AI functions
  seed/             fictional Harbor Point dataset (file generator + idempotent seed)
migrations/         Alembic (initial schema 0001)
scripts/manage.py   init | seed | reset-demo | evaluate | evaluate-ai | verify-audit | export-scenarios
tests/              170 pytest tests
```

## Request flow: import

```
POST /imports/preview (multipart)
  → permission check (imports.commit) → parsers.validate_content (allow-list, size, signature)
  → parse_content → map_headers (exact/alias) → normalize_row → classify vs DB (NEW/UPDATE/UNCHANGED/CONFLICT/STALE)
  → stage file under data/uploads/_staging/<token> → preview JSON (nothing written to the database)
POST /imports/commit {preview_token}
  → re-analyse staged bytes (SHA-256 check) → single transaction:
      source_file + import_batch → source_records (+ row errors) → apply NEW/UPDATE to canonical tables
      → replace declared_references → resolve_project → audit IMPORT_COMMITTED → run_assessment → commit
  → any exception: rollback, record a FAILED source_file, return a sanitised error
```

## Request flow: assessment

```
run_assessment(project)
  load_active_configs (latest rule_versions) → build_context (read-only snapshot)
  → evaluate: primary rules → classify → PREDECESSOR_BLOCKED → reclassify
  → FINDING_OWNER_UNASSIGNED (workflow) → upsert findings by fingerprint (+ evidence)
  → system status changes (condition cleared → RESOLVED, still present after resolution → REOPENED)
  → activity_assessments (history) → data_quality_snapshots → ASSESSMENT_RUN audit event
```

## Key design properties

| Property | How |
|---|---|
| Deterministic | Rules are pure functions; reference date is fixed configuration; evaluation checks re-runs are identical |
| Explainable | Every finding: rule code + version, inputs, evidence; every classification: stored reasoning and history |
| Traceable | Every canonical record links to a source record (file, row, revision, hash); every link records how it was made |
| Fail-closed | Missing / unknown / ambiguous information produces findings; locked rules; AI output is advisory and validated |
| Human control | Review workflow is separate from classification; every action audited; no autonomous writes |
| Order-independent | Relationships derive from declared references and are re-resolved on every import |
| Local-first | SQLite by default; Ollama on loopback only; no cloud dependency |

## Deployment shapes

- `make dev`: uvicorn (reload) on :8000 + Vite dev server on :5173 proxying `/api`.
- `make serve`: one process; FastAPI serves `frontend/dist` (`BUILDSIGNAL_SERVE_FRONTEND=true`).
- `docker compose up`: backend container + nginx container (see [deployment.md](deployment.md)).
