"""Authorisation and hardening tests for the student-facing surface.

These cover the fixes made alongside the admin build: session ownership, the
authenticated vision endpoint, and the production configuration guard. They are
regression tests — each one fails against the previous behaviour.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    import edututor_api.main as main
    from edututor_api.auth.service import init_auth
    from edututor_api.security.ratelimit import reset_all_limiters
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._sessions.clear()
    init_auth(db_path=tmp_path / "users.db", secret="test-secret")
    reset_all_limiters()
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def ready_pack_id(client: TestClient) -> Iterator[str]:
    import edututor_api.main as main

    pack_id = "ncea_l1_physics_waves"
    pack = main._registry.require(pack_id)
    original = pack.status
    pack.status = "ready"
    try:
        yield pack_id
    finally:
        pack.status = original


def _register(client: TestClient, email: str) -> dict[str, Any]:
    body: dict[str, Any] = client.post(
        "/auth/register",
        json={"email": email, "password": "password123", "name": "Learner", "role": "student"},
    ).json()
    return body


# --- session ownership -------------------------------------------------------


def test_turn_endpoint_requires_authentication(client: TestClient, ready_pack_id: str) -> None:
    _register(client, "owner@example.com")
    start = client.post("/api/session", json={"pack_id": ready_pack_id}).json()
    client.cookies.clear()
    resp = client.post(f"/api/session/{start['session_id']}/turn", json={"answer": "anything"})
    assert resp.status_code == 401


def test_another_student_cannot_drive_someone_elses_session(
    client: TestClient, ready_pack_id: str
) -> None:
    """A leaked session id must not be enough to submit answers as that student."""

    _register(client, "owner2@example.com")
    start = client.post("/api/session", json={"pack_id": ready_pack_id}).json()
    session_id = start["session_id"]

    _register(client, "intruder@example.com")
    resp = client.post(f"/api/session/{session_id}/turn", json={"answer": "hijacked"})
    assert resp.status_code == 404


def test_owner_can_still_drive_their_own_session(client: TestClient, ready_pack_id: str) -> None:
    _register(client, "owner3@example.com")
    start = client.post("/api/session", json={"pack_id": ready_pack_id}).json()
    resp = client.post(
        f"/api/session/{start['session_id']}/turn",
        json={"answer": start["sample_answers"]["strong"]},
    )
    assert resp.status_code == 200
    assert resp.json()["band"] in {"A", "M", "E", "N"}


def test_chat_turn_requires_authentication(client: TestClient, ready_pack_id: str) -> None:
    _register(client, "chatowner@example.com")
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    client.cookies.clear()
    resp = client.post(f"/api/chat/{start['session_id']}", json={"message": "hi"})
    assert resp.status_code == 401


def test_chat_turn_hides_other_students_sessions(client: TestClient, ready_pack_id: str) -> None:
    """The response is the same friendly 'expired' fallback as a missing session,
    so the endpoint cannot be used to discover live session ids."""

    _register(client, "chatowner2@example.com")
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()

    _register(client, "chatintruder@example.com")
    resp = client.post(f"/api/chat/{start['session_id']}", json={"message": "whose session?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["session_expired"] is True

    missing = client.post("/api/chat/definitely-not-a-session", json={"message": "hello"}).json()
    assert missing["content"] == body["content"]


# --- vision ------------------------------------------------------------------


def test_vision_endpoint_requires_authentication(client: TestClient) -> None:
    """Unauthenticated callers must not be able to spend provider tokens."""

    client.cookies.clear()
    resp = client.post(
        "/api/vision",
        files={"image": ("work.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert resp.status_code == 401


def test_vision_rejects_oversized_uploads(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import edututor_api.main as main
    from edututor_api.config import settings

    _register(client, "uploader@example.com")
    monkeypatch.setattr(settings, "max_upload_bytes", 1024)

    class _StubVision:
        async def complete_vision_with_usage(self, **_: Any) -> tuple[str, Any]:
            raise AssertionError("oversized upload should never reach the provider")

    monkeypatch.setattr(main, "_vision_client", _StubVision())
    resp = client.post(
        "/api/vision",
        files={"image": ("big.png", b"x" * 4096, "image/png")},
    )
    assert resp.status_code == 413


# --- configuration guard -----------------------------------------------------


def test_production_config_guard_flags_insecure_deployments() -> None:
    from edututor_api.config import (
        InsecureConfigurationError,
        Settings,
        assert_production_config,
        production_config_errors,
    )

    unsafe = Settings(
        environment="production",
        session_secret="dev-only-change-me-in-production",
        expose_reset_token=True,
        admin_require_mfa=False,
    )
    problems = production_config_errors(unsafe)
    assert len(problems) == 3
    assert any("SESSION_SECRET" in p for p in problems)
    assert any("EXPOSE_RESET_TOKEN" in p for p in problems)
    assert any("ADMIN_REQUIRE_MFA" in p for p in problems)

    with pytest.raises(InsecureConfigurationError):
        assert_production_config(unsafe)


def test_production_config_guard_passes_a_sound_deployment() -> None:
    from edututor_api.config import Settings, assert_production_config, production_config_errors

    safe = Settings(
        environment="production",
        session_secret="a-long-random-value-from-the-secret-store",
        expose_reset_token=False,
        admin_require_mfa=True,
    )
    assert production_config_errors(safe) == []
    assert_production_config(safe)


def test_guard_is_silent_outside_production() -> None:
    """Development keeps working with the built-in defaults."""

    from edututor_api.config import Settings, production_config_errors

    dev = Settings(environment="development", session_secret="dev-only-change-me-in-production")
    assert production_config_errors(dev) == []
