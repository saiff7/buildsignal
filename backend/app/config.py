"""Application configuration.

All settings can be overridden with environment variables (prefix ``BUILDSIGNAL_``) or a ``.env``
file at the repository root. ``OLLAMA_BASE_URL`` and ``OLLAMA_MODEL`` are also accepted without
the prefix, matching common Ollama conventions.
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"),
        env_prefix="BUILDSIGNAL_",
        extra="ignore",
    )

    app_name: str = "BuildSignal"
    environment: str = "local"
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'buildsignal.db'}"

    # Fixed reference date so that every classification is reproducible. In a live deployment this
    # would be "today"; for the demo it is pinned and can be changed through configuration.
    demo_reference_date: date = date(2026, 11, 16)
    lookahead_weeks: int = 3

    upload_dir: Path = BACKEND_DIR / "data" / "uploads"
    max_upload_mb: float = 10.0
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    ai_enabled: bool = True
    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434",
        validation_alias=AliasChoices("OLLAMA_BASE_URL", "BUILDSIGNAL_OLLAMA_BASE_URL"),
    )
    ollama_model: str = Field(
        default="qwen3:8b", validation_alias=AliasChoices("OLLAMA_MODEL", "BUILDSIGNAL_OLLAMA_MODEL")
    )
    ai_timeout_seconds: float = 90.0
    ai_max_retries: int = 1

    log_level: str = "INFO"
    # Serve the built frontend (frontend/dist) from the API process. Useful for single-process deployment.
    serve_frontend: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)


@lru_cache
def get_settings() -> Settings:
    return Settings()
