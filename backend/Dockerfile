# BuildSignal API (+ optional built UI). Python 3.12 with uv.
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --extra postgres
COPY backend/ ./
COPY docs/ /app/docs/
COPY README.md /app/README.md
RUN useradd --create-home --uid 10001 buildsignal && mkdir -p /app/backend/data && chown -R buildsignal /app/backend/data
USER buildsignal
EXPOSE 8000
CMD ["sh", "-c", "uv run --no-dev python scripts/manage.py init && uv run --no-dev python scripts/manage.py seed && uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port 8000"]
