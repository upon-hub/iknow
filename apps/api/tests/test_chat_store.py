"""Tests for the persisted chat-message store and history endpoint.

Covers the Phase-A chat-memory feature: chat turns are durable per
(student, pack), so switching courses (or reloading) restores the transcript
instead of starting blank, and the tutor keeps conversation context.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from edututor_api.storage.chat_store import ChatMessage, JsonlChatStore


async def _append(
    store: JsonlChatStore,
    student_id: str,
    pack_id: str,
    role: str,
    content: str,
    concept_id: str | None = None,
) -> None:
    await store.append(
        ChatMessage(
            student_id=student_id,
            pack_id=pack_id,
            concept_id=concept_id,
            role=role,
            content=content,
        )
    )


def test_read_history_filters_by_student_and_pack(tmp_path: Path) -> None:
    async def go() -> None:
        store = JsonlChatStore(tmp_path / "chat.jsonl")
        await _append(store, "alice", "waves", "user", "what is frequency?")
        await _append(store, "alice", "waves", "assistant", "frequency is cycles per second")
        await _append(store, "alice", "algebra", "user", "solve for x")
        await _append(store, "bob", "waves", "user", "hi")

        waves = await store.read_history(student_id="alice", pack_id="waves")
        assert [m.content for m in waves] == [
            "what is frequency?",
            "frequency is cycles per second",
        ]

        algebra = await store.read_history(student_id="alice", pack_id="algebra")
        assert [m.content for m in algebra] == ["solve for x"]

        bob = await store.read_history(student_id="bob", pack_id="waves")
        assert [m.content for m in bob] == ["hi"]

    asyncio.run(go())


def test_read_history_is_chronological(tmp_path: Path) -> None:
    async def go() -> None:
        store = JsonlChatStore(tmp_path / "chat.jsonl")
        for i in range(5):
            await _append(store, "alice", "waves", "user", f"msg {i}")
        msgs = await store.read_history(student_id="alice", pack_id="waves")
        assert [m.content for m in msgs] == [f"msg {i}" for i in range(5)]

    asyncio.run(go())


def test_read_history_limit_returns_recent(tmp_path: Path) -> None:
    async def go() -> None:
        store = JsonlChatStore(tmp_path / "chat.jsonl")
        for i in range(10):
            await _append(store, "alice", "waves", "user", f"msg {i}")
        msgs = await store.read_history(student_id="alice", pack_id="waves", limit=3)
        assert [m.content for m in msgs] == ["msg 7", "msg 8", "msg 9"]

    asyncio.run(go())


def test_read_history_exact_id_match(tmp_path: Path) -> None:
    """student_id 'alice' must not match 'alice2'."""
    async def go() -> None:
        store = JsonlChatStore(tmp_path / "chat.jsonl")
        await _append(store, "alice", "waves", "user", "one")
        await _append(store, "alice2", "waves", "user", "two")
        msgs = await store.read_history(student_id="alice", pack_id="waves")
        assert [m.content for m in msgs] == ["one"]

    asyncio.run(go())


def test_read_history_empty_when_no_file(tmp_path: Path) -> None:
    async def go() -> None:
        store = JsonlChatStore(tmp_path / "nonexistent" / "chat.jsonl")
        assert await store.read_history(student_id="alice", pack_id="waves") == []

    asyncio.run(go())
