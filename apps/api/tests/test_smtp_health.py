"""SMTP config validation and health probe tests.

Constructs fresh ``Settings`` instances per test case to avoid mutating the
process-wide singleton and to cover missing-config fallback and invalid-port
scenarios without touching a real relay.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from edututor_api.config import Settings
from edututor_api.services.smtp_health import check_smtp_reachable, validate_smtp_config


def _settings(**kwargs: object) -> Settings:
    """Build a Settings object with SMTP fields overridden and all optional secrets
    absent so the validator focuses on the SMTP block."""
    defaults: dict[str, object] = {
        "anthropic_api_key": None,
        "openai_api_key": None,
        "azure_foundry_api_key": None,
        "azure_foundry_base_url": None,
        "llm_provider": None,
        "smtp_host": None,
        "smtp_port": 587,
        "smtp_tls": True,
        "smtp_user": None,
        "smtp_password": None,
        "smtp_from": None,
    }
    defaults.update(kwargs)
    return Settings(**defaults)  # type: ignore[arg-type]


def test_missing_smtp_config_reports_errors() -> None:
    cfg = _settings()
    errors = validate_smtp_config(overrides=cfg)
    assert errors["smtp_host"] is not None
    assert errors["smtp_from"] is not None
    assert errors["smtp_port"] is None


def test_invalid_smtp_port_is_rejected() -> None:
    cfg = _settings(smtp_host="smtp.example.com", smtp_from="noreply@example.com", smtp_port=70000)
    errors = validate_smtp_config(overrides=cfg)
    assert errors["smtp_port"] == "SMTP port must be 1-65535, got 70000"


def test_auth_mismatch_without_password_is_rejected() -> None:
    cfg = _settings(
        smtp_host="smtp.example.com",
        smtp_from="noreply@example.com",
        smtp_user="user@example.com",
    )
    errors = validate_smtp_config(overrides=cfg)
    assert errors["smtp_password"] is not None


def test_reachable_check_reports_configured_but_unreachable() -> None:
    cfg = _settings(
        smtp_host="192.0.2.1",  # TEST-NET-1 — no real server
        smtp_from="noreply@example.com",
        smtp_port=587,
    )
    status = check_smtp_reachable(timeout=1.0, overrides=cfg)
    assert status.configured is True
    assert status.reachable is False
    assert status.host == "192.0.2.1"
    assert status.port == 587
    assert "Could not connect" in (status.error or "")


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # Point the store at a temp file and ensure no API key / SMTP env leaks in.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM", raising=False)
    monkeypatch.delenv("SMTP_USER", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    monkeypatch.setenv("SMTP_PORT", "587")

    import edututor_api.main as main
    from edututor_api.auth.service import init_auth
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._sessions.clear()
    init_auth(db_path=tmp_path / "users.db", secret="test-secret")
    with TestClient(main.app) as c:
        yield c


def test_health_endpoint_includes_smtp_block(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert "smtp" in body
    smtp = body["smtp"]
    assert "configured" in smtp
    assert "reachable" in smtp
    assert "auth" in smtp
    assert "password" not in str(smtp).lower()


def test_health_smtp_returns_503_when_unconfigured(client: TestClient) -> None:
    # Default test fixture has no SMTP env, so SMTP is unconfigured.
    resp = client.get("/api/health/smtp")
    assert resp.status_code == 503
    body = resp.json()
    assert body["configured"] is False
    assert body["reachable"] is False
    assert body["error"] is not None
