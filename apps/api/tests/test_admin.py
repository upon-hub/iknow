"""Admin console integration tests: list users, reset password, delete account.

Verifies the admin guard (only allow-listed emails pass) and the three admin
operations against a temp SQLite DB.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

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
    from edututor_api.config import settings
    from edututor_api.storage.event_store import JsonlEventStore

    # The settings singleton is created at import time, so set the admin allow-list
    # directly rather than via env (which would be read too late).
    monkeypatch.setattr(settings, "admin_emails", "admin@example.com")
    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._sessions.clear()
    init_auth(db_path=tmp_path / "users.db", secret="test-secret")
    with TestClient(main.app) as c:
        yield c


def _register(client: TestClient, email: str, role: str = "student") -> dict:
    return client.post(
        "/auth/register",
        json={"email": email, "password": "password123", "name": "U", "role": role},
    ).json()


def test_admin_guard_rejects_non_admin(client: TestClient) -> None:
    _register(client, "student@example.com")
    resp = client.get("/admin/users")
    assert resp.status_code == 403


def test_admin_can_list_users(client: TestClient) -> None:
    _register(client, "student@example.com")
    _register(client, "admin@example.com")
    resp = client.get("/admin/users")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    emails = {u["email"] for u in body["users"]}
    assert emails == {"student@example.com", "admin@example.com"}
    # No password hash leaks.
    assert all("password_hash" not in u for u in body["users"])


def test_admin_reset_password(client: TestClient) -> None:
    student = _register(client, "student@example.com")
    _register(client, "admin@example.com")
    resp = client.post(
        "/admin/users/reset-password",
        json={"user_id": student["id"], "new_password": "newpassword123"},
    )
    assert resp.status_code == 200
    assert resp.json()["email"] == "student@example.com"

    # Old password no longer works; new one does.
    client.post("/auth/logout")
    bad = client.post(
        "/auth/login", json={"email": "student@example.com", "password": "password123"}
    )
    assert bad.status_code == 401
    good = client.post(
        "/auth/login", json={"email": "student@example.com", "password": "newpassword123"}
    )
    assert good.status_code == 200


def test_admin_delete_user(client: TestClient) -> None:
    student = _register(client, "student@example.com")
    _register(client, "admin@example.com")
    resp = client.post("/admin/users/delete", json={"user_id": student["id"]})
    assert resp.status_code == 200
    assert resp.json()["deleted_email"] == "student@example.com"

    listing = client.get("/admin/users").json()
    assert listing["total"] == 1
    assert listing["users"][0]["email"] == "admin@example.com"


def test_admin_reset_missing_user_404(client: TestClient) -> None:
    _register(client, "admin@example.com")
    resp = client.post(
        "/admin/users/reset-password",
        json={"user_id": "user_nonexistent", "new_password": "whatever123"},
    )
    assert resp.status_code == 404


def test_admin_update_role(client: TestClient) -> None:
    student = _register(client, "student@example.com")
    _register(client, "admin@example.com")
    resp = client.post(
        "/admin/users/update-role",
        json={"user_id": student["id"], "role": "parent"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["email"] == "student@example.com"
    assert body["role"] == "parent"

    listing = client.get("/admin/users").json()
    target = next(u for u in listing["users"] if u["email"] == "student@example.com")
    assert target["role"] == "parent"


def test_admin_update_role_missing_user_404(client: TestClient) -> None:
    _register(client, "admin@example.com")
    resp = client.post(
        "/admin/users/update-role",
        json={"user_id": "user_nonexistent", "role": "parent"},
    )
    assert resp.status_code == 404
