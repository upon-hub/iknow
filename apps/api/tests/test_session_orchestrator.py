"""Session orchestrator + event store — offline, end-to-end with the stub LLM."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from edututor_api.curriculum.pack import load_pack
from edututor_api.llm.client import StubLLMClient
from edututor_api.models.domain.mastery import Hurdle, Surface
from edututor_api.services.session_orchestrator import Phase, Session
from edututor_api.storage.event_store import JsonlEventStore


def _stub() -> StubLLMClient:
    def extract(_s: str, _p: str) -> dict[str, Any]:
        return {"evidence": [{"criterion_id": "x", "status": "met", "justification": "ok"}]}

    def grade(_s: str, _p: str) -> dict[str, Any]:
        return {"band": "E", "reasoning": "r", "confidence": 1.0}

    return StubLLMClient({"ex": extract, "gr": grade})


def _session(tmp_path: Path) -> Session:
    pack = load_pack("ncea_l1_physics_waves")
    return Session(
        student_id="s",
        concept_id=pack.criteria[0].concept,
        pack=pack,
        llm=_stub(),
        store=JsonlEventStore(tmp_path / "events.jsonl"),
        model_extract="ex",
        model_grade="gr",
        surface=Surface.CHAT,
    )


def test_state_machine_advances_through_phases(tmp_path: Path) -> None:
    async def go() -> None:
        s = _session(tmp_path)
        assert s.open() is Phase.ANCHOR
        t1 = await s.submit("q1", "a1")
        assert t1.phase is Phase.ANCHOR and t1.next_phase is Phase.STANDARD_PRACTICE
        t2 = await s.submit("q2", "a2")
        assert t2.phase is Phase.STANDARD_PRACTICE and t2.next_phase is Phase.TRANSFER_CHALLENGE
        t3 = await s.submit("q3", "a3")
        assert t3.phase is Phase.TRANSFER_CHALLENGE and t3.next_phase is Phase.CLOSE

    asyncio.run(go())


def test_events_persisted_and_mastery_projects(tmp_path: Path) -> None:
    async def go() -> None:
        s = _session(tmp_path)
        s.open()
        await s.submit("q1", "a1")
        await s.submit("q2", "a2")
        await s.submit("q3", "a3")

        events = await s.store.read_all()
        assert len(events) == 3
        assert {e.hurdle for e in events} == {Hurdle.SOLVE, Hurdle.EXPLAIN, Hurdle.TRANSFER}
        # Provider/model are recorded for future reliability comparison.
        assert all(e.provider_name == "unknown" for e in events)
        assert all(e.model_name == "unknown" for e in events)

        m = await s.mastery()
        assert m.attempts == 3
        # All three hurdles at Excellence, fresh -> score ~1.0, but not Owned (one
        # session, one surface, zero days, no spaced retest).
        assert m.score > 0.99
        assert not m.owned

    asyncio.run(go())


def test_append_only_store_accumulates(tmp_path: Path) -> None:
    async def go() -> None:
        store = JsonlEventStore(tmp_path / "e.jsonl")
        s1 = _session(tmp_path)
        s1.store = store
        s1.open()
        await s1.submit("q", "a")
        # second session, same store -> events accumulate, not overwrite
        s2 = _session(tmp_path)
        s2.store = store
        s2.open()
        await s2.submit("q", "a")
        assert len(await store.read_all()) == 2

    asyncio.run(go())
