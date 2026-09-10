"""Tests for parent<->student link consent and child-account creation.

Covers the new consent flow (parent requests, student approves/rejects) and the
parent-created child account endpoint. Uses a temp SQLite DB + temp event store.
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
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._sessions.clear()
    init_auth(db_path=tmp_path / "users.db", secret="test-secret")
    with TestClient(main.app) as c:
        yield c


def _register(client: TestClient, email: str, role: str) -> dict[str, Any]:
    body: dict[str, Any] = client.post(
        "/auth/register",
        json={"email": email, "password": "password123", "name": "U", "role": role},
    ).json()
    return body


def _login(client: TestClient, email: str) -> None:
    client.post("/auth/login", json={"email": email, "password": "password123"})


def test_link_requires_student_consent(client: TestClient) -> None:
    student = _register(client, "student@example.com", "student")
    _register(client, "parent@example.com", "parent")

    # Parent requests a link — must NOT be linked yet.
    req = client.post(
        "/api/parent/children/link", json={"student_email": "student@example.com"}
    ).json()
    assert req["pending"] is True
    assert req["linked"] is False

    # Parent still cannot see the student's rollup before consent.
    resp = client.get(f"/api/parent/{student['id']}")
    assert resp.status_code == 403

    # Student sees the pending request.
    _login(client, "student@example.com")
    pending = client.get("/auth/link-requests").json()
    assert len(pending) == 1
    assert pending[0]["parent_email"] == "parent@example.com"

    # Student approves.
    approved = client.post(
        "/auth/link-requests/respond",
        json={"request_id": pending[0]["id"], "approve": True},
    ).json()
    assert approved["status"] == "approved"

    # Parent can now see the child.
    _login(client, "parent@example.com")
    children = client.get("/api/parent/children").json()["children"]
    assert any(c["linked_user_id"] == student["id"] for c in children)


def test_student_can_reject_link(client: TestClient) -> None:
    student = _register(client, "student@example.com", "student")
    _register(client, "parent@example.com", "parent")

    req = client.post(
        "/api/parent/children/link", json={"student_email": "student@example.com"}
    ).json()

    _login(client, "student@example.com")
    rejected = client.post(
        "/auth/link-requests/respond",
        json={"request_id": req["request_id"], "approve": False},
    ).json()
    assert rejected["status"] == "rejected"

    # Parent is still not linked.
    _login(client, "parent@example.com")
    children = client.get("/api/parent/children").json()["children"]
    assert not any(c["linked_user_id"] == student["id"] for c in children)


def test_link_request_is_idempotent(client: TestClient) -> None:
    _register(client, "student@example.com", "student")
    _register(client, "parent@example.com", "parent")

    first = client.post(
        "/api/parent/children/link", json={"student_email": "student@example.com"}
    ).json()
    second = client.post(
        "/api/parent/children/link", json={"student_email": "student@example.com"}
    ).json()
    assert first["request_id"] == second["request_id"]


def test_parent_can_create_child_account(client: TestClient) -> None:
    _register(client, "parent@example.com", "parent")

    resp = client.post(
        "/auth/children/create-account",
        json={
            "name": "Alex",
            "email": "alex@example.com",
            "password": "password123",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["student"]["email"] == "alex@example.com"
    assert body["student"]["role"] == "student"
    assert body["child"]["linked_user_id"] == body["student"]["id"]

    # The child is immediately linked to the parent.
    children = client.get("/api/parent/children").json()["children"]
    assert any(c["linked_user_id"] == body["student"]["id"] for c in children)


def test_create_child_account_duplicate_email_conflict(client: TestClient) -> None:
    _register(client, "parent@example.com", "parent")
    _register(client, "alex@example.com", "student")
    _login(client, "parent@example.com")

    resp = client.post(
        "/auth/children/create-account",
        json={
            "name": "Alex",
            "email": "alex@example.com",
            "password": "password123",
        },
    )
    assert resp.status_code == 409


def test_non_parent_cannot_create_child_account(client: TestClient) -> None:
    _register(client, "student@example.com", "student")

    resp = client.post(
        "/auth/children/create-account",
        json={
            "name": "Alex",
            "email": "alex2@example.com",
            "password": "password123",
        },
    )
    assert resp.status_code == 403
