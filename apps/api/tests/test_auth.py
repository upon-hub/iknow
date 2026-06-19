"""Auth + RBAC tests, end-to-end through the HTTP layer on a temp SQLite DB.

Proves the real access control: register/login/logout/me, wrong-password rejection,
duplicate email, session cookie round-trip, and that role guards actually block.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # Point the DB at an isolated temp SQLite file and use a real (non-dev) secret so
    # the security path is exercised. Import modules AFTER env is set so the engine
    # binds to the temp DB.
    db_path = tmp_path / "test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path}")
    monkeypatch.setenv("SESSION_SECRET", "test-secret-not-dev-default")

    # Fresh import of config + db + app so the new env is picked up.
    import importlib

    import edututor_api.config as config_mod
    importlib.reload(config_mod)
    import edututor_api.db as db_mod
    importlib.reload(db_mod)
    # Reload modules that captured settings/engine at import time.
    import edututor_api.auth.security as sec_mod
    importlib.reload(sec_mod)
    import edututor_api.auth.deps as deps_mod
    importlib.reload(deps_mod)
    import edututor_api.auth.routes as routes_mod
    importlib.reload(routes_mod)

    asyncio.run(db_mod.create_all())

    # Build a minimal app with just the auth router + a guarded probe route, so this
    # test is independent of the demo endpoints.
    from edututor_api.models.db.user import Role, User

    app = FastAPI()
    app.include_router(routes_mod.router)

    parent_guard = deps_mod.require_role(Role.PARENT)

    @app.get("/probe/parent")
    async def _parent_only(user: User = Depends(parent_guard)) -> dict[str, str]:
        return {"ok": user.email}

    with TestClient(app) as c:
        yield c


def test_register_login_me_logout_flow(client: TestClient) -> None:
    r = client.post(
        "/api/auth/register",
        json={"email": "Parent@Example.com", "password": "supersecret1", "display_name": "Mum"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["email"] == "parent@example.com"  # normalised
    assert body["role"] == "parent"

    # cookie persists in the TestClient jar -> /me works
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "parent@example.com"

    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_wrong_password_rejected(client: TestClient) -> None:
    client.post("/api/auth/register", json={"email": "a@b.com", "password": "rightpass1"})
    client.post("/api/auth/logout")
    bad = client.post("/api/auth/login", json={"email": "a@b.com", "password": "wrongpass1"})
    assert bad.status_code == 401


def test_duplicate_email_conflict(client: TestClient) -> None:
    client.post("/api/auth/register", json={"email": "dup@b.com", "password": "password12"})
    again = client.post("/api/auth/register", json={"email": "dup@b.com", "password": "password12"})
    assert again.status_code == 409


def test_self_registration_cannot_create_admin(client: TestClient) -> None:
    r = client.post(
        "/api/auth/register",
        json={"email": "sneaky@b.com", "password": "password12", "role": "admin"},
    )
    assert r.status_code == 201
    assert r.json()["role"] == "parent"  # downgraded


def test_role_guard_blocks_student_from_parent_route(client: TestClient) -> None:
    # Register a student (allowed via API for the test) and confirm the parent-only
    # probe rejects them.
    client.post(
        "/api/auth/register",
        json={"email": "kid@b.com", "password": "password12", "role": "student"},
    )
    # logged in as student now
    assert client.get("/probe/parent").status_code == 403


def test_parent_passes_parent_route(client: TestClient) -> None:
    client.post("/api/auth/register", json={"email": "mum@b.com", "password": "password12"})
    ok = client.get("/probe/parent")
    assert ok.status_code == 200
    assert ok.json()["ok"] == "mum@b.com"


def test_me_requires_auth(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
