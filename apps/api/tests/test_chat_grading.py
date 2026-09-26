"""Integration tests for chat-posed grading (Phase A "chat connects to mastery").

Verifies the chat flow can now emit an AttemptEvent when the student explicitly
submits a your-turn answer for grading (mode == "answer"):
  * posing a practice question records a pending question on the session;
  * submitting with mode=answer grades it, returns band feedback, and emits an
    AttemptEvent (so the parent report picks it up);
  * the raw mastery score is NEVER in the response (band code only);
  * ablation: mode=answer with no pending question does NOT emit an event and
    falls through to a normal chat reply.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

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
    return resp.json()


def test_answer_mode_without_pending_is_normal_chat(client: TestClient, ready_pack_id: str) -> None:
    """Ablation: mode=answer with no pending question must not grade or emit."""
    import asyncio

    import edututor_api.main as main

    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    sid = start["session_id"]

    resp = client.post(f"/api/chat/{sid}", json={"message": "hello", "mode": "answer"})
    body = resp.json()
    # Falls through to a normal reply; no grade payload.
    assert body.get("grade") is None
    assert body.get("role") == "assistant"

    async def read_events() -> list[Any]:
        return await main._store.read_all()

    evs = asyncio.run(read_events())
    # No pending question -> no event must be emitted.
    assert evs == []


def test_practice_then_answer_emits_event_and_returns_band(
    client: TestClient, ready_pack_id: str
) -> None:
    """End-to-end: pose practice -> submit answer -> band feedback + AttemptEvent."""
    import edututor_api.main as main

    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    sid = start["session_id"]

    # Pose a practice question so the session records a pending question.
    client.post(
        f"/api/chat/{sid}",
        json={"message": "give me a practice question", "mode": "practice"},
    )

    # Submit an answer for grading.
    resp = client.post(f"/api/chat/{sid}", json={"message": "my answer", "mode": "answer"})
    body = resp.json()
    assert body["mode"] == "answer"
    # Band feedback is present; the raw mastery score is NOT.
    assert body.get("grade") is not None
    assert "band_code" in body["grade"]
    assert "score" not in body
    assert "mastery" not in body

    # An AttemptEvent was emitted against the Explain hurdle.
    import asyncio

    async def read_events() -> list[Any]:
        return await main._store.read_all()

    evs = asyncio.run(read_events())
    assert len(evs) == 1
    assert evs[0].hurdle.value == "explain"
