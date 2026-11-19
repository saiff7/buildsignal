"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import activities, findings, imports, operations, projects, quality, rules
from app.config import REPO_DIR, get_settings
from app.core.exceptions import NotFoundError, install_exception_handlers
from app.core.logging import configure_logging

DESCRIPTION = """
**BuildSignal — Construction Workfront Readiness & Data Integrity Platform** (portfolio prototype).

Ingests exported construction records, normalises them into a relational model, links them across systems,
runs deterministic readiness rules and produces evidence-backed findings for human review.

*Administrative coordination signal only. BuildSignal does not authorize construction work, establish safety,
verify field conditions or replace professional judgment.* All demo data is synthetic and fictional.

Write operations require the `X-Demo-User` header: a **simulated** identity used to demonstrate server-side role
checks. It is not authentication.
"""


def create_app() -> FastAPI:
    s = get_settings()
    configure_logging(s.log_level)
    app = FastAPI(
        title="BuildSignal API",
        version="0.1.0",
        description=DESCRIPTION,
        openapi_tags=[
            {"name": n}
            for n in (
                "projects",
                "activities",
                "imports",
                "findings",
                "data quality",
                "rules",
                "analytics",
                "ai",
                "audit",
                "roi",
                "evaluations",
                "system",
            )
        ],
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", "X-Demo-User"],
    )
    install_exception_handlers(app)
    for module in (projects, activities, imports, findings, quality, rules, operations):
        app.include_router(module.router)
    if s.serve_frontend:
        _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    """Optionally serve the built React app (frontend/dist) from the API process (single-process mode)."""
    dist = (REPO_DIR / "frontend" / "dist").resolve()
    index = dist / "index.html"
    if not index.exists():
        return
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist):
            return FileResponse(candidate)
        if path.startswith("api/"):
            raise NotFoundError("API route not found.")
        return FileResponse(index)


app = create_app()
