"""Append-only event store — zero-infrastructure JSONL file.

This is the minimum-infra substrate for Phase 1: no Postgres, no Redis, no NATS.
It still honours the architecture's hard rules:
  * events are append-only (open mode 'a', never rewritten);
  * mastery is computed as a projection on read (mastery_engine), never cached here.

The interface is async so swapping in asyncpg later (Phase B) is a drop-in: callers
already `await` reads and writes. File IO is offloaded to a thread to keep the event
loop unblocked.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from edututor_api.models.domain.mastery import AttemptEvent


class JsonlEventStore:
    """One JSONL file, one event per line. Single-household scale (CLAUDE.md Phase A)."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()

    async def append(self, event: AttemptEvent) -> None:
        line = event.model_dump_json() + "\n"
        async with self._lock:  # serialise writers; appends stay atomic per line
            await asyncio.to_thread(self._append_sync, line)

    def _append_sync(self, line: str) -> None:
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(line)

    async def read_all(
        self, *, concept_id: str | None = None, student_id: str | None = None
    ) -> list[AttemptEvent]:
        raw = await asyncio.to_thread(self._read_sync)
        events = [AttemptEvent.model_validate_json(line) for line in raw if line.strip()]
        return [
            e
            for e in events
            if (concept_id is None or e.concept_id == concept_id)
            and (student_id is None or e.student_id == student_id)
        ]

    def _read_sync(self) -> list[str]:
        if not self._path.exists():
            return []
        with self._path.open("r", encoding="utf-8") as fh:
            return fh.readlines()
