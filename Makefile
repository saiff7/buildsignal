# BuildSignal — local-first developer commands (macOS / Linux).
# Requires: uv (Python 3.12 is installed by uv if missing) and Node.js 20+ with npm.

SHELL := /bin/bash
BACKEND := backend
FRONTEND := frontend
UV := uv run --directory $(BACKEND)
API_PORT ?= 8000

.PHONY: help install init seed backend frontend dev build serve test test-backend lint format evaluate evaluate-ai azure-package \
        verify-audit reset-demo e2e export-scenarios clean

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[1m%-16s\033[0m %s\n", $$1, $$2}'

install: ## Install backend (uv, Python 3.12) and frontend (npm) dependencies
	cd $(BACKEND) && uv sync --python 3.12
	cd $(FRONTEND) && npm ci --no-audit --no-fund

init: ## Create / migrate the database (Alembic) and register default rule versions
	$(UV) python scripts/manage.py init

seed: ## Load the fictional Harbor Point demo project (idempotent)
	$(UV) python scripts/manage.py seed

backend: ## Run the API on http://127.0.0.1:8000 (auto-reload)
	$(UV) uvicorn app.main:app --host 127.0.0.1 --port $(API_PORT) --reload

frontend: ## Run the UI dev server on http://127.0.0.1:5173 (proxies /api to the backend)
	cd $(FRONTEND) && npm run dev

dev: ## Run backend and frontend together (Ctrl+C stops both)
	@trap 'kill 0' INT TERM EXIT; \
	$(UV) uvicorn app.main:app --host 127.0.0.1 --port $(API_PORT) --reload & \
	(cd $(FRONTEND) && npm run dev) & \
	wait

build: ## Production build of the frontend (frontend/dist)
	cd $(FRONTEND) && npm run build

serve: build ## Single process: serve the built UI and the API on http://127.0.0.1:8000
	cd $(BACKEND) && BUILDSIGNAL_SERVE_FRONTEND=true uv run uvicorn app.main:app --host 127.0.0.1 --port $(API_PORT)

test: test-backend ## Run backend tests and the frontend type-check + production build
	cd $(FRONTEND) && npm run build

test-backend: ## Run the Pytest suite (no language model required)
	$(UV) pytest

lint: ## Ruff lint + format check, TypeScript type-check
	$(UV) ruff check .
	$(UV) ruff format --check .
	cd $(FRONTEND) && npx tsc -b --noEmit

format: ## Auto-format backend code
	$(UV) ruff format .
	$(UV) ruff check . --fix

evaluate: ## Run the 71 golden scenarios + seed ground truth; persist and write evaluation/results/*.json
	$(UV) python scripts/manage.py evaluate

evaluate-ai: ## Optional: evaluate AI field-note extraction against a local Ollama model (records NOT_RUN if absent)
	$(UV) python scripts/manage.py evaluate-ai

verify-audit: ## Recompute and verify the hash-chained audit log
	$(UV) python scripts/manage.py verify-audit

reset-demo: ## Delete the local database and uploads, re-create and re-seed
	$(UV) python scripts/manage.py reset-demo

export-scenarios: ## Export golden scenarios (inputs + expectations) to backend/evaluation/golden_scenarios.json
	$(UV) python scripts/manage.py export-scenarios

e2e: ## Playwright UI tests (requires `make serve` running and `npx playwright install chromium` once)
	cd $(FRONTEND) && npx playwright test

azure-package: ## Build dist-azure/buildsignal-azure.zip for Azure App Service (Free F1)
	./deploy/azure/build_package.sh

clean: ## Remove build artefacts (keeps the database)
	rm -rf $(FRONTEND)/dist dist-azure $(BACKEND)/.pytest_cache $(BACKEND)/.ruff_cache
