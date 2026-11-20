#!/usr/bin/env bash
# App Service (Linux, Python) startup command: `bash backend/scripts/azure_startup.sh`
# Migrates and seeds the database (idempotent), then serves the API and the built UI on one port.
# With the default Azure settings the SQLite database lives under /tmp, so the public demo resets to the
# fictional seed data whenever App Service restarts the app.
set -euo pipefail
cd "$(dirname "$0")/.."
python scripts/manage.py init
python scripts/manage.py seed
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips="*"
