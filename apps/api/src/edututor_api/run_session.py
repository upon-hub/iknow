"""End-to-end Phase-1 demo — runs a full session with ZERO infrastructure.

Drives one Wave Behaviour session through the state machine (anchor -> practice ->
transfer), grading each answer with the real marking pipeline, appending events to a
JSONL file, and printing the mastery projection afterwards.

  # offline smoke run (scripted grader, no key, no infra):
  uv run python -m edututor_api.run_session --demo

  # real run against live provider:
  uv run python -m edututor_api.run_session
"""

from __future__ import annotations

import argparse
import asyncio
import tempfile
from pathlib import Path
from typing import Any

from edututor_api.curriculum.pack import load_pack
from edututor_api.llm.client import LLMClient, StubLLMClient
from edututor_api.llm.provider import build_llm
from edututor_api.models.domain.mastery import Surface
from edututor_api.services.session_orchestrator import Session
from edututor_api.storage.event_store import JsonlEventStore

PACK_ID = "ncea_l1_physics_waves"
STUDENT = "student_a"

# (phase question, student answer) pairs for the three graded phases.
_SCRIPT = [
    ("A wave has frequency 2 Hz and wavelength 3 m. Find its speed.", "v = f λ = 2 × 3 = 6 m/s."),
    (
        "Explain why a water wave refracts when it slows entering shallow water.",
        "It slows down, frequency stays the same so by v=fλ the wavelength shrinks; the "
        "speed change across the boundary bends it.",
    ),
    (
        "Use the law of reflection to explain how a periscope lets you see over a wall.",
        "Two 45° mirrors: light reflects at 45° each time (angle in = angle out), turning it "
        "90° then back to horizontal, so you see over the wall with an upright image.",
    ),
]


def _demo_llm() -> StubLLMClient:
    """Scripted grader: returns a high band so the demo shows progression without a key."""

    def extract(_s: str, _p: str) -> dict[str, Any]:
        return {"evidence": [{"criterion_id": "x", "status": "met", "justification": "ok"}]}

    bands = iter(["A", "M", "E"])

    def grade(_s: str, _p: str) -> dict[str, Any]:
        return {"band": next(bands, "M"), "reasoning": "scripted demo grade", "confidence": 0.9}

    return StubLLMClient({"stub-extract": extract, "stub-grade": grade})


async def run(*, demo: bool) -> None:
    pack = load_pack(PACK_ID)
    concept = pack.criteria[0].concept  # first concept in the pack

    if demo:
        llm: LLMClient = _demo_llm()
        model_extract, model_grade = "stub-extract", "stub-grade"
        store_path = Path(tempfile.mkdtemp()) / "events.jsonl"
    else:
        llm, model_extract, model_grade, _, is_live, provider = build_llm()
        if not is_live:
            raise SystemExit(
                "No live LLM provider configured. Set OPENAI_API_KEY, AZURE_FOUNDRY_API_KEY, "
                "or ANTHROPIC_API_KEY, or use --demo for the offline run."
            )
        print(f"Using live provider: {provider}")
        store_path = Path("data") / "events.jsonl"

    store = JsonlEventStore(store_path)
    session = Session(
        student_id=STUDENT,
        concept_id=concept,
        pack=pack,
        llm=llm,
        store=store,
        model_extract=model_extract,
        model_grade=model_grade,
        provider_name=provider if not demo else "stub",
        model_name=model_grade,
        surface=Surface.CHAT,
    )

    print(f"\n=== SESSION {session.session_id[:8]} — concept: {concept} ===")
    print(f"open -> {session.open()}")
    for question, answer in _SCRIPT:
        turn = await session.submit(question, answer)
        band = turn.band_code if turn.band_code is not None else "-"
        print(f"  [{turn.phase.value}] graded {band}  -> next: {turn.next_phase.value}")
    print(f"close -> {session.close()}")

    m = await session.mastery()
    print("\n--- MASTERY PROJECTION (internal; never shown to student) ---")
    print(f"  score................ {m.score:.3f}")
    print(f"  parent display state. {m.display_state.value}")
    print(f"  attempts............. {m.attempts}")
    print(f"  distinct surfaces.... {m.distinct_surfaces}")
    print(f"  days since first seen {m.days_since_first_seen:.4f}")
    print(f"  passed spaced retest. {m.passed_spaced_retest}")
    print(f"  OWNED gate........... {m.owned}")
    print(f"\n  events persisted at: {store_path}")
    print(
        "  (Owned is False here as expected: gate needs >=5 attempts, >=2 surfaces, "
        ">=7 days, and a passed spaced retest.)\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a Phase-1 EduTutor session end-to-end.")
    parser.add_argument("--demo", action="store_true", help="offline scripted run, no API key")
    args = parser.parse_args()
    asyncio.run(run(demo=args.demo))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
