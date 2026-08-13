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
    session_secret: str = "dev-only-change-me-in-production"
    auth_db_path: str = "data/users.db"

    # Administration & security.
    # Key for secrets held at rest (SMTP password, TOTP seeds). Falls back to
    # session_secret when unset, so a zero-config deployment still encrypts;
    # set it explicitly to rotate the session secret without losing them.
    secret_encryption_key: str | None = None
    # Second factor on the admin console. Only turn this off for a local
    # console — the production startup guard refuses a deployment without it.
    admin_require_mfa: bool = True
    # Echo password-reset tokens in the API response. Development only: it lets
    # anyone who knows an address take the account over. Refused in production.
    expose_reset_token: bool = False
    # Email of the account promoted to admin at startup, if it exists. Intended
    # for first-run bootstrap; prefer `python -m edututor_api.scripts.create_admin`.
    admin_bootstrap_email: str | None = None
    # Cap on uploaded images, so an unbounded body cannot exhaust memory.
    max_upload_bytes: int = 8 * 1024 * 1024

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


settings = Settings()


# Values that must never survive into a production deployment. The check runs at
# startup (see main.py) rather than on import, so tooling and tests that only
# import the module are unaffected.
_INSECURE_SESSION_SECRETS = frozenset(
    {"dev-only-change-me-in-production", "dev-only-secret-change-me", "test-secret", ""}
)


class InsecureConfigurationError(RuntimeError):
    """Raised when a production deployment is missing a required secret."""


def production_config_errors(cfg: Settings | None = None) -> list[str]:
    """Configuration problems that make a production deployment unsafe.

    Returned rather than raised so the caller decides between refusing to boot
    (production) and logging a warning (everything else).
    """

    config = cfg if cfg is not None else settings
    if config.environment.strip().lower() != "production":
        return []

    problems: list[str] = []
    if config.session_secret.strip() in _INSECURE_SESSION_SECRETS:
        problems.append(
            "SESSION_SECRET is still the built-in default — every session cookie "
            "is forgeable. Set it to a long random value."
        )
    if config.expose_reset_token:
        problems.append(
            "EXPOSE_RESET_TOKEN is on, which returns password-reset tokens to any "
            "caller. Turn it off outside development."
        )
    if not config.admin_require_mfa:
        problems.append(
            "ADMIN_REQUIRE_MFA is off, leaving the admin console on a password alone."
        )
    return problems


def assert_production_config(cfg: Settings | None = None) -> None:
    """Refuse to start a production deployment with an unsafe configuration."""

    problems = production_config_errors(cfg)
    if problems:
        raise InsecureConfigurationError(
            "refusing to start in production:\n  - " + "\n  - ".join(problems)
        )
