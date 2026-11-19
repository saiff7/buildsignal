"""Test fixtures. Tests never need a language model or network access."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="buildsignal-tests-")
os.environ["BUILDSIGNAL_DATABASE_URL"] = f"sqlite:///{_TMP}/unused.db"
os.environ["BUILDSIGNAL_UPLOAD_DIR"] = f"{_TMP}/uploads"
os.environ["BUILDSIGNAL_AI_ENABLED"] = "false"
os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:9"  # unreachable on purpose

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.evaluation.runner import _isolated_session, _setup_project  # noqa: E402
from app.services.evaluation.scenarios import R  # noqa: E402


@pytest.fixture
def db() -> Session:
    s = _isolated_session()
    yield s
    s.close()


@pytest.fixture
def project(db):
    return _setup_project(db, "TEST-1")


@pytest.fixture(scope="module")
def seeded_db() -> Session:
    from app.seed.seed import run_seed

    s = _isolated_session()
    with tempfile.TemporaryDirectory() as tmp:
        run_seed(s, reference_date=R, files_dir=Path(tmp), store_files=False)
    yield s
    s.close()


@pytest.fixture(scope="module")
def client(seeded_db) -> TestClient:
    def _override():
        yield seeded_db

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


PE = {"X-Demo-User": "5"}  # Lena Sorensen, Project Engineer (simulated)
BSA = {"X-Demo-User": "8"}  # Victor Lindqvist, Business Systems Analyst
FOREMAN = {"X-Demo-User": "10"}  # read-only trade foreman
