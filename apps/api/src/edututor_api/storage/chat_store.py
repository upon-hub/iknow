"""Append-only chat-message store — zero-infrastructure JSONL file.

The symmetric sibling of ``event_store.py``: chat history is a time-ordered,
append-only transcript keyed by (student_id, pack_id). It gives the tutor chat
a durable memory across subject switches, browser reloads, and process restarts
— the same Phase-A "no Postgres / no Redis" substrate the event store already
uses.

Design notes:
  * One JSONL file, one message per line (append-only, never rewritten).
  * History is read back filtered by (student_id, pack_id) and returned in
    chronological order, so the frontend can re-render a scrollable transcript
    when the student switches back to a course.
  * The async interface mirrors ``JsonlEventStore`` so a future asyncpg swap
    (Phase B) is a drop-in.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """One persisted chat turn. ``role`` is ``user`` or ``assistant``."""

    student_id: str
    pack_id: str
    concept_id: str | None = None
    role: str
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class JsonlChatStore:
    """One JSONL file, one chat message per line. Single-household scale (Phase A)."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()

    async def append(self, message: ChatMessage) -> None:
        line = message.model_dump_json() + "\n"
        async with self._lock:  # serialise writers; appends stay atomic per line
            await asyncio.to_thread(self._append_sync, line)

    def _append_sync(self, line: str) -> None:
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(line)

    async def read_history(
        self,
        *,
        student_id: str,
        pack_id: str,
        limit: int | None = None,
    ) -> list[ChatMessage]:
        """Return the (student, pack) transcript in chronological order.

        ``limit`` (when set) returns only the most recent N messages, oldest-first
        — used to bound the context window fed to the LLM.
        """
        raw = await asyncio.to_thread(self._read_sync)
        messages: list[ChatMessage] = []
        for line in raw:
            if not line.strip():
                continue
            msg = ChatMessage.model_validate_json(line)
            if msg.student_id == student_id and msg.pack_id == pack_id:
                messages.append(msg)
        if limit is not None:
            messages = messages[-limit:]
        return messages

    def _read_sync(self) -> list[str]:
        if not self._path.exists():
            return []
        with self._path.open("r", encoding="utf-8") as fh:
            return fh.readlines()
