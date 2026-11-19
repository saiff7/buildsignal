"""Local-only LLM provider (Ollama).

Guardrails enforced here:
  * Only loopback hosts (127.0.0.1, localhost, ::1) are accepted — no remote inference.
  * The model is given no tools and cannot make HTTP requests or write anything.
  * Structured output is requested with a JSON schema and validated with Pydantic afterwards.
  * Timeouts and a bounded retry count; any failure falls back to manual review.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from app.config import get_settings
from app.core.exceptions import ServiceUnavailableError, ValidationFailedError

log = logging.getLogger("buildsignal.ai")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def validate_local_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or (parsed.hostname or "") not in LOOPBACK_HOSTS:
        raise ValidationFailedError(
            "AI inference is restricted to a local Ollama host (127.0.0.1, localhost or ::1).", code="non_local_ai_host"
        )
    return url.rstrip("/")


class LLMProvider(Protocol):
    model: str

    def chat_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]: ...


class OllamaProvider:
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        retries: int | None = None,
    ):
        s = get_settings()
        self.base_url = validate_local_url(base_url or s.ollama_base_url)
        self.model = model or s.ollama_model
        self.timeout = timeout or s.ai_timeout_seconds
        self.retries = s.ai_max_retries if retries is None else retries

    def status(self) -> dict[str, Any]:
        try:
            r = httpx.get(f"{self.base_url}/api/tags", timeout=3.0)
            r.raise_for_status()
            models = [m.get("name") for m in r.json().get("models", [])]
        except (httpx.HTTPError, ValueError):
            return {
                "available": False,
                "model": self.model,
                "model_installed": False,
                "host": self.base_url,
                "detail": "Ollama is not reachable. Core functionality is unaffected.",
            }
        return {
            "available": self.model in models,
            "model": self.model,
            "model_installed": self.model in models,
            "host": self.base_url,
            "detail": "Ready" if self.model in models else f"Model {self.model} is not installed locally.",
        }

    def chat_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "stream": False,
            "think": False,
            "format": schema,
            "options": {"temperature": 0, "seed": 7, "num_predict": 700},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        last_error = "unknown error"
        for attempt in range(self.retries + 1):
            try:
                r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
                r.raise_for_status()
                content = r.json().get("message", {}).get("content", "")
                return json.loads(content)
            except httpx.TimeoutException:
                last_error = "timeout"
            except httpx.HTTPError as exc:
                last_error = f"http error ({type(exc).__name__})"
            except (ValueError, json.JSONDecodeError):
                last_error = "model returned invalid JSON"
            log.warning("AI call failed (attempt %s/%s): %s", attempt + 1, self.retries + 1, last_error)
        raise ServiceUnavailableError(f"Local model call failed: {last_error}.", code="ai_unavailable")


def get_provider() -> OllamaProvider:
    return OllamaProvider()
