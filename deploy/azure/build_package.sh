#!/usr/bin/env bash
# Build the App Service zip: dist-azure/buildsignal-azure.zip
#   requirements.txt          (exported from uv.lock; pandas/numpy omitted because the app never imports them)
#   backend/{app,migrations,scripts,seed_data,alembic.ini}
#   frontend/dist             (pre-built UI, served by FastAPI)
#   docs/, README.md          (served by the in-app Documentation page)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/dist-azure"
STAGE="$OUT/package"
rm -rf "$OUT" && mkdir -p "$STAGE/backend" "$STAGE/frontend"

(cd "$ROOT/frontend" && npm run build >/dev/null)
(cd "$ROOT/backend" && uv export --frozen --no-dev --no-hashes --no-emit-project \
    --no-emit-package pandas --no-emit-package numpy -o "$STAGE/requirements.txt" >/dev/null)

cp -R "$ROOT/backend/app" "$ROOT/backend/migrations" "$ROOT/backend/scripts" "$ROOT/backend/seed_data" \
      "$ROOT/backend/alembic.ini" "$STAGE/backend/"
cp -R "$ROOT/frontend/dist" "$STAGE/frontend/dist"
cp -R "$ROOT/docs" "$STAGE/docs"
cp "$ROOT/README.md" "$STAGE/README.md"
find "$STAGE" -name "__pycache__" -type d -prune -exec rm -rf {} +
rm -rf "$STAGE/docs/screenshots"   # keep the upload small; screenshots are for the repository README

(cd "$STAGE" && zip -qr "$OUT/buildsignal-azure.zip" .)
echo "Built $OUT/buildsignal-azure.zip ($(du -h "$OUT/buildsignal-azure.zip" | cut -f1))"
