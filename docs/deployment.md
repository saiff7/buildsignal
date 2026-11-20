# Deployment

## Local (recommended)

Prerequisites: macOS or Linux, [uv](https://docs.astral.sh/uv/), Node.js 20+ and npm. Tested on macOS (Apple Silicon) with uv 0.9, Python 3.12.14 and Node 24.

```bash
make install      # backend: uv sync --python 3.12 · frontend: npm ci
make init         # alembic upgrade head + default rule versions
make seed         # Harbor Point demo (idempotent: re-running changes nothing)
make dev          # API http://127.0.0.1:8000 (OpenAPI at /docs) + UI http://127.0.0.1:5173
```

Run the pieces separately with `make backend` and `make frontend`.

### Single-process mode

```bash
make serve        # builds frontend/dist and serves UI + API on http://127.0.0.1:8000
```

### Reset

```bash
make reset-demo   # deletes the SQLite database and uploads, migrates and re-seeds
```

## Configuration

All settings come from environment variables or `.env` (see `.env.example`): database URL, reference date, lookahead length, upload directory and size cap, CORS origins, AI settings, frontend serving and log level.

### PostgreSQL

```bash
cd backend && uv sync --extra postgres
export BUILDSIGNAL_DATABASE_URL=postgresql+psycopg://buildsignal:buildsignal@127.0.0.1:5432/buildsignal
make init seed
```

Models use portable SQLAlchemy types and the migration is generated with batch mode for SQLite compatibility. The test suite runs on SQLite; PostgreSQL was not exercised in the build environment.

### Optional AI

```bash
ollama pull qwen3:8b          # or set OLLAMA_MODEL to another local model
ollama serve                  # must listen on a loopback address
```

The *Audit & Operations → System* tab and the top bar show model availability. With no model, AI features degrade to template explanations and are otherwise unavailable; everything else works.

## Docker (optional)

```bash
docker compose up --build                 # UI http://localhost:8080, API http://localhost:8000
docker compose --profile postgres up      # adds a PostgreSQL container (set BUILDSIGNAL_DATABASE_URL)
```

The backend container migrates and seeds on start, runs as a non-root user, and stores data in a named volume. AI is disabled in compose because the backend accepts only loopback Ollama hosts. **These Docker files have not been executed in the build environment** (Docker daemon unavailable); treat them as a starting point.

## Operational checks

```bash
make verify-audit   # recompute the audit hash chain
make evaluate       # rule-engine + seed ground-truth evaluation (non-zero exit on failure or false clear)
make test           # backend tests + frontend production build
```

## Azure App Service — Free F1 (public demo)

The public demo runs on the **Free F1** Linux App Service plan, which has a hard quota (60 CPU minutes a day, 1 GB RAM) and stops at its limit instead of billing. Nothing else is created: no container registry, Application Insights, Log Analytics, storage account or database service.

```bash
make azure-package                                   # builds dist-azure/buildsignal-azure.zip (UI pre-built)
APP_NAME=buildsignal-<unique> ./deploy/azure/deploy_f1.sh
```

`deploy_f1.sh` creates a resource group, an F1 plan (it aborts if the plan is any other SKU) and a Python 3.12 web app, sets the configuration below, and zip-deploys. Azure installs `requirements.txt` during deployment (pandas and numpy are omitted because the application never imports them).

| Setting | Value | Why |
|---|---|---|
| Startup command | `bash backend/scripts/azure_startup.sh` | migrate + seed (idempotent), then uvicorn on `$PORT` |
| `BUILDSIGNAL_SERVE_FRONTEND` | `true` | one process serves the UI and the API |
| `BUILDSIGNAL_DATABASE_URL` | `sqlite:////tmp/buildsignal/buildsignal.db` | fast local disk; the demo **resets to the fictional seed** whenever Azure restarts the app |
| `BUILDSIGNAL_AI_ENABLED` | `false` | Ollama only runs on a local machine; the app degrades gracefully |
| `BUILDSIGNAL_MAX_UPLOAD_MB` | `2` | smaller public upload limit |
| `BUILDSIGNAL_ENVIRONMENT` | `azure-demo` | shows a "public demo · fictional data · resets automatically" banner |
| HTTPS only / FTPS disabled | on / off | basic hardening |

Expect a slow first page load after idle (F1 has no "Always On"). Remove everything with `az group delete -n buildsignal-rg`.
