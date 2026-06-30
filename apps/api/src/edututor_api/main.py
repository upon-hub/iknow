"""FastAPI app — the MVP demo surface.

One process, one command, zero infrastructure:
    uv run uvicorn edututor_api.main:app --reload --port 8000

Serves both the JSON API and an embedded two-panel demo UI (student session on the
left, parent dashboard on the right). Events persist to an append-only JSONL file;
mastery is re-projected on every read (never cached) — the architecture's invariants
hold with no DB/Redis/NATS.

Endpoints:
  GET  /                      -> demo UI
  GET  /api/health            -> liveness + whether grading is live Claude or offline
  POST /api/session           -> start a session, returns first question
  POST /api/session/{id}/turn -> submit an answer, get the grade + next question
  GET  /api/parent/{student}  -> parent-safe rollup (categorical states only)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from edututor_api.api.questions import PHASE_QUESTIONS, SAMPLE_ANSWERS
from edututor_api.auth.dependency import current_parent, current_user
from edututor_api.auth.models import UserResponse
from edututor_api.auth.routes import router as auth_router
from edututor_api.auth.service import init_auth
from edututor_api.config import settings
from edututor_api.curriculum.pack import load_pack
from edututor_api.llm.provider import build_llm
from edututor_api.models.domain.mastery import DisplayState, Surface
from edututor_api.services.digest import render_html, render_text
from edututor_api.services.mastery_engine import project_concept
from edututor_api.services.rollup_engine import build_weekly_rollup
from edututor_api.services.session_orchestrator import Phase, Session
from edututor_api.storage.event_store import JsonlEventStore

PACK_ID = "ncea_l1_physics_waves"
DATA_DIR = Path("data")
_UI = Path(__file__).parent / "static" / "demo.html"

app = FastAPI(title="iKnow — AI Edu Tutor (Phase A)", version="0.1.0")

# Process-wide singletons. Single-household scale (CLAUDE.md Phase A).
_llm, _model_extract, _model_grade, _is_live = build_llm()
_pack = load_pack(PACK_ID)
_store = JsonlEventStore(DATA_DIR / "events.jsonl")
_sessions: dict[str, Session] = {}

# Auth: point the SQLite store + JWT secret at the configured values.
init_auth(db_path=settings.auth_db_path, secret=settings.session_secret)

app.include_router(auth_router)


class StartRequest(BaseModel):
    student_id: str = "student_a"


class StartResponse(BaseModel):
    session_id: str
    concept_id: str
    phase: Phase
    question: str
    sample_answers: dict[str, str]


class TurnRequest(BaseModel):
    answer: str


class TurnResponse(BaseModel):
    phase: Phase
    band: str | None
    reasoning: str
    next_phase: Phase
    done: bool
    next_question: str | None
    sample_answers: dict[str, str] | None
    mastery: dict[str, Any]


def _mastery_payload(student_id: str, concept_id: str, events: list[Any]) -> dict[str, Any]:
    """Internal + parent-safe views in one payload. The raw score is included only
    under an explicit 'internal' key so the UI can keep it out of the parent panel."""
    m = project_concept(concept_id, events)
    return {
        "internal": {  # never render this in a parent-facing surface
            "score": round(m.score, 3),
            "hurdle_scores": {h.value: round(v, 3) for h, v in m.hurdle_scores.items()},
        },
        "parent": {  # safe to show a parent
            "display_state": m.display_state.value,
            "attempts": m.attempts,
            "distinct_surfaces": m.distinct_surfaces,
            "days_since_first_seen": (
                round(m.days_since_first_seen, 2) if m.days_since_first_seen is not None else None
            ),
            "passed_spaced_retest": m.passed_spaced_retest,
            "owned": m.owned,
        },
    }


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return _UI.read_text(encoding="utf-8")


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "grading": "live-claude" if _is_live else "offline-heuristic",
        "pack": PACK_ID,
        "concept": _pack.criteria[0].concept,
    }


@app.post("/api/session", response_model=StartResponse)
async def start_session(
    req: StartRequest,
    user: UserResponse = Depends(current_user),
) -> StartResponse:
    # Authenticated student id replaces the old hardcoded "student_a".
    student_id = user.id if user.role == "student" else req.student_id
    concept = _pack.criteria[0].concept
    session = Session(
        student_id=student_id,
        concept_id=concept,
        pack=_pack,
        llm=_llm,
        store=_store,
        model_extract=_model_extract,
        model_grade=_model_grade,
        surface=Surface.CHAT,
    )
    session.open()  # -> ANCHOR
    _sessions[session.session_id] = session
    return StartResponse(
        session_id=session.session_id,
        concept_id=concept,
        phase=session.phase,
        question=PHASE_QUESTIONS[session.phase],
        sample_answers=SAMPLE_ANSWERS[session.phase],
    )


@app.post("/api/session/{session_id}/turn", response_model=TurnResponse)
async def submit_turn(session_id: str, req: TurnRequest) -> TurnResponse:
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="unknown session")
    if session.phase not in PHASE_QUESTIONS:
        raise HTTPException(status_code=409, detail="session already complete")

    question = PHASE_QUESTIONS[session.phase]
    turn = await session.submit(question, req.answer)

    done = turn.next_phase not in PHASE_QUESTIONS
    if done:
        session.close()

    events = await _store.read_all(concept_id=session.concept_id, student_id=session.student_id)
    return TurnResponse(
        phase=turn.phase,
        band=turn.band.code if turn.band is not None else None,
        reasoning=turn.reasoning,
        next_phase=turn.next_phase,
        done=done,
        next_question=None if done else PHASE_QUESTIONS[turn.next_phase],
        sample_answers=None if done else SAMPLE_ANSWERS[turn.next_phase],
        mastery=_mastery_payload(session.student_id, session.concept_id, events),
    )


@app.get("/api/parent/{student_id}")
async def parent_rollup(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),
) -> dict[str, Any]:
    """Parent dashboard data — categorical states only, no raw scores, no per-turn
    detail (CLAUDE.md invariants). Only parents can reach this route."""
    events = await _store.read_all(student_id=student_id)
    concepts = sorted({e.concept_id for e in events})

    cards = []
    counts = {s.value: 0 for s in DisplayState}
    for concept_id in concepts:
        m = project_concept(concept_id, events)
        counts[m.display_state.value] += 1
        cards.append(
            {
                "concept_id": concept_id,
                "display_state": m.display_state.value,
                "attempts": m.attempts,
                "owned": m.owned,
            }
        )

    total_sessions = len({e.session_id for e in events})
    return {
        "student_id": student_id,
        "summary": counts,
        "total_sessions": total_sessions,
        "concepts": cards,
    }


@app.get("/api/parent/{student_id}/rollup")
async def parent_weekly_rollup(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),
) -> dict[str, Any]:
    """Phase-2 weekly rollup: multi-concept, clustered, with trajectory. The model is
    score-free by construction (see models/domain/rollup.py). Parents only."""
    events = await _store.read_all(student_id=student_id)
    rollup = build_weekly_rollup(student_id, events, concept_clusters=_pack.concept_clusters())
    return {"headline": rollup.headline(), **rollup.model_dump(mode="json")}


@app.get("/api/parent/{student_id}/digest", response_class=PlainTextResponse)
async def parent_digest_text(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),
) -> str:
    """Preview the Saturday digest (plain text) for this student. Parents only."""
    events = await _store.read_all(student_id=student_id)
    rollup = build_weekly_rollup(student_id, events, concept_clusters=_pack.concept_clusters())
    return render_text(rollup)


@app.get("/api/parent/{student_id}/digest.html", response_class=HTMLResponse)
async def parent_digest_html(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),
) -> str:
    """Preview the Saturday digest (HTML email body) for this student. Parents only."""
    events = await _store.read_all(student_id=student_id)
    rollup = build_weekly_rollup(student_id, events, concept_clusters=_pack.concept_clusters())
    return render_html(rollup)
