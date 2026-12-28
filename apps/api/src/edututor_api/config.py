"""Configuration for the marking spike.

Phase-A scope: only what the marking pipeline needs. No DB / Redis / NATS here.
Model IDs follow the project convention (CLAUDE.md): Haiku for classification-style
work (rubric extraction), Sonnet for reasoning (grade assignment), Opus reserved for
hard escalations.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

# Public placeholder: this repo is open source, so anyone can read this value.
DEFAULT_SESSION_SECRET = "dev-only-change-me-in-production"
MIN_SESSION_SECRET_LENGTH = 32


class Settings(BaseSettings):
    """Runtime settings. The API key is optional so the stub path and the metrics
    tests run with no secrets; it is only required when a real provider client is
    actually invoked."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    azure_foundry_api_key: str | None = None
    azure_foundry_base_url: str | None = None
    azure_foundry_vision_model: str = "gpt-5.4-nano"

    # Explicit provider selection. When None, the factory infers from which API key
    # is set (OpenAI preferred, then Azure Foundry, then Anthropic, else offline heuristic).
    llm_provider: str | None = None

    # Chat model used by the tutor chat endpoint (plain text, not structured JSON).
    model_chat: str = "claude-haiku-4-5-20251001"

    # Two-call marking pipeline: cheap extractor, stronger grader.
    model_extract: str = "claude-haiku-4-5-20251001"
    model_grade: str = "claude-sonnet-4-6"

    # Deterministic marking: temperature stays at 0.
    temperature: float = 0.0
    max_tokens: int = 1024

    # Auth / S1.
    environment: str = "development"  # "production" enables secure cookies
    session_secret: str = DEFAULT_SESSION_SECRET  # set SESSION_SECRET outside development
    auth_db_path: str = "data/users.db"

    # Admin access: comma-separated list of emails that may use the admin console.
    # When empty, the admin console is disabled (403 for everyone).
    admin_emails: str = ""

    # Error alerting: optional free-tier hook. If set, structured errors are POSTed.
    slack_webhook_url: str | None = None

    # Optional SMTP relay for the Saturday digest worker. When absent, the worker
    # falls back to file-only delivery so tests and local development still work.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_tls: bool = True
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None


def check_session_secret(environment: str, secret: str) -> list[str]:
    """Guard the JWT signing secret.

    In production, refuse the public default or a short secret: anyone could forge a
    login token for any account. Elsewhere, return warnings so the server still starts
    for local demos but the log says plainly that the secret is unsafe.
    """
    problems: list[str] = []
    if secret == DEFAULT_SESSION_SECRET:
        problems.append("SESSION_SECRET is the public default from the repo")
    elif len(secret) < MIN_SESSION_SECRET_LENGTH:
        problems.append(f"SESSION_SECRET is shorter than {MIN_SESSION_SECRET_LENGTH} characters")
    if problems and environment == "production":
        raise RuntimeError(
            "Refusing to start: "
            + "; ".join(problems)
            + ". Set SESSION_SECRET to 32+ random characters."
        )
    return problems


settings = Settings()
