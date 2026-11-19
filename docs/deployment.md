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
