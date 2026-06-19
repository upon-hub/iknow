"""Configuration for the marking spike.

Phase-A scope: only what the marking pipeline needs. No DB / Redis / NATS here.
Model IDs follow the project convention (CLAUDE.md): Haiku for classification-style
work (rubric extraction), Sonnet for reasoning (grade assignment), Opus reserved for
hard escalations.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings. The API key is optional so the stub path and the metrics
    tests run with no secrets; it is only required when the real Anthropic client
    is actually invoked."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    anthropic_api_key: str | None = None

    # Two-call marking pipeline: cheap extractor, stronger grader.
    model_extract: str = "claude-haiku-4-5-20251001"
    model_grade: str = "claude-sonnet-4-6"

    # Deterministic marking: temperature stays at 0.
    temperature: float = 0.0
    max_tokens: int = 1024

    # Database. Production sets DATABASE_URL to a Postgres async DSN
    # (postgresql+asyncpg://...). When unset we fall back to a local SQLite file so
    # dev and CI run with no DB server. Fly injects DATABASE_URL automatically when a
    # Postgres app is attached.
    database_url: str = "sqlite+aiosqlite:///data/iknow.db"

    # Secret used to sign session cookies. MUST be overridden in production
    # (set SESSION_SECRET in Fly secrets). The default is only for local dev.
    session_secret: str = "dev-only-insecure-change-me"

    # Mark session cookies 'secure' (HTTPS-only). True in production; False for local
    # http dev and tests. Set COOKIE_SECURE=true in Fly secrets.
    cookie_secure: bool = False

    @property
    def normalized_database_url(self) -> str:
        """Accept a plain 'postgresql://' DSN (what Fly/most hosts provide) and
        upgrade it to the async driver SQLModel needs."""
        url = self.database_url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+asyncpg://", 1)
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+asyncpg://", 1)
        return url


settings = Settings()
