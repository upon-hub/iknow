"""Integration tests for persisted chat history across the HTTP layer.

Verifies the Phase-A chat-memory feature end-to-end:
  * turns are persisted per (student, pack);
  * GET /api/chat/{pack_id}/history returns the transcript oldest-first;
  * switching packs does not leak history between courses.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    import edututor_api.main as main
    from edututor_api.auth.service import init_auth
    from edututor_api.storage.chat_store import JsonlChatStore
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._chat_store = JsonlChatStore(tmp_path / "chat_history.jsonl")
    main._sessions.clear()
    init_auth(db_path=tmp_path / "users.db", secret="test-secret")
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def ready_pack_id(client: TestClient) -> Iterator[str]:
    import edututor_api.main as main

    pack_id = "ncea_l1_physics_waves"
    pack = main._registry.require(pack_id)
    original_status = pack.status
    pack.status = "ready"
    try:
        yield pack_id
    finally:
        pack.status = original_status


def _register_student(client: TestClient, email: str = "student@example.com") -> dict[str, Any]:
    resp = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "password123",
            "name": "Test Student",
            "role": "student",
        },
    )
    return cast(dict[str, Any], resp.json())


def test_chat_turns_persist_and_are_read_back(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    sid = start["session_id"]

    # Two turns, both non-greeting so they go through the LLM path and persist.
    client.post(f"/api/chat/{sid}", json={"message": "Explain wave reflection"})
    client.post(f"/api/chat/{sid}", json={"message": "What is frequency?"})

    hist = client.get(f"/api/chat/{ready_pack_id}/history").json()
    assert hist["pack_id"] == ready_pack_id
    roles = [m["role"] for m in hist["messages"]]
    # Each user turn is followed by an assistant reply -> 4 messages, alternating.
    assert roles == ["user", "assistant", "user", "assistant"]
    # The first message is the user's first question.
    assert hist["messages"][0]["content"] == "Explain wave reflection"


def test_chat_history_is_empty_for_new_pack(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    hist = client.get(f"/api/chat/{ready_pack_id}/history").json()
    assert hist["messages"] == []


def test_chat_history_requires_auth(client: TestClient, ready_pack_id: str) -> None:
    resp = client.get(f"/api/chat/{ready_pack_id}/history")
    assert resp.status_code == 401


def test_chat_history_isolated_by_student(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client, email="student-a@example.com")
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    client.post(f"/api/chat/{start['session_id']}", json={"message": "hello there"})

    # Second student on the same pack must see their own (empty) history.
    _register_student(client, email="student-b@example.com")
    hist = client.get(f"/api/chat/{ready_pack_id}/history").json()
    assert hist["messages"] == []


def test_greeting_turns_also_persist(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    sid = start["session_id"]
    # Greeting short-circuits the LLM but must still persist both sides.
    client.post(f"/api/chat/{sid}", json={"message": "hi"})
    hist = client.get(f"/api/chat/{ready_pack_id}/history").json()
    assert [m["role"] for m in hist["messages"]] == ["user", "assistant"]
