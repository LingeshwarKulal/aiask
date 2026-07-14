"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings.

    Secrets are deliberately read only from the environment; no source-code
    fallback is provided.
    """

    app_api_key: str | None
    openai_api_key: str | None
    openai_model: str
    openai_base_url: str | None
    openrouter_referer: str | None
    openrouter_title: str | None
    audit_log_path: Path
    trusted_proxy_headers: bool

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            app_api_key=os.getenv("APP_API_KEY"),
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            openai_base_url=os.getenv("OPENAI_BASE_URL"),
            openrouter_referer=os.getenv("OPENROUTER_HTTP_REFERER"),
            openrouter_title=os.getenv("OPENROUTER_X_TITLE"),
            audit_log_path=PROJECT_ROOT / "logs" / "audit.log",
            trusted_proxy_headers=os.getenv("TRUSTED_PROXY_HEADERS", "false").lower()
            in {"1", "true", "yes"},
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings for dependency injection."""
    return Settings.from_environment()
