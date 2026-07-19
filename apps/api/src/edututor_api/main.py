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
  GET  /api/packs             -> catalogue of all loaded curriculum packs
  GET  /api/packs/{pack_id}   -> full detail for one pack
  POST /api/session           -> start a session (accepts pack_id), returns first question
  POST /api/session/{id}/turn -> submit an answer, get the grade + next question
  GET  /api/parent/{student}  -> parent-safe rollup (categorical states only)
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from edututor_api.api.questions import PHASE_QUESTIONS, SAMPLE_ANSWERS
from edututor_api.auth.dependency import current_parent, current_user
from edututor_api.auth.models import UserResponse
from edututor_api.auth.routes import router as auth_router
from edututor_api.auth.service import init_auth
from edututor_api.config import settings
from edututor_api.curriculum.pack import PackRegistry, load_pack
from edututor_api.llm.provider import build_llm, build_vision_client
from edututor_api.models.domain.mastery import DisplayState, Surface
from edututor_api.services.digest import render_html, render_text
from edututor_api.services.mastery_engine import project_concept
from edututor_api.services.rollup_engine import build_weekly_rollup
from edututor_api.services.session_orchestrator import Phase, Session
from edututor_api.storage.event_store import JsonlEventStore

DEFAULT_PACK_ID = "ncea_l1_physics_waves"
DATA_DIR = Path("data")
_UI = Path(__file__).parent / "static" / "demo.html"
_PARENT_UI = Path(__file__).parent / "static" / "parent-dashboard.html"
VISION_SYSTEM_PROMPT = (
    "You are iKnow, an education-focused vision evaluator. Analyze student work "
    "from images clearly and constructively. Identify visible reasoning, mistakes, "
    "misconceptions, and useful next learning steps."
)
VISION_DEFAULT_PROMPT = (
    "Analyze this image for educational evaluation. Describe the visible work, "
    "identify any mistakes or misconceptions, and suggest next learning steps."
)

app = FastAPI(title="iKnow — AI Edu Tutor (Phase A)", version="0.1.0")

# Process-wide singletons. Single-household scale (CLAUDE.md Phase A).
_llm, _model_extract, _model_grade, _is_live = build_llm()
_vision_client = build_vision_client()
_registry = PackRegistry()  # loads every pack under packages/curriculum-packs/
_store = JsonlEventStore(DATA_DIR / "events.jsonl")
_sessions: dict[str, Session] = {}

# Auth: point the SQLite store + JWT secret at the configured values.
init_auth(db_path=settings.auth_db_path, secret=settings.session_secret)

app.include_router(auth_router)


class StartRequest(BaseModel):
    student_id: str = "student_a"
    pack_id: str | None = None  # optional; defaults to DEFAULT_PACK_ID


class StartResponse(BaseModel):
    session_id: str
    pack_id: str
    credential_schema: str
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


def _question_for_phase(pack: Any, phase: Phase) -> str:
    """Use the pack's question if it has one; otherwise fall back to the legacy
    hardcoded PHASE_QUESTIONS (so old demo behaviour is preserved)."""
    q = pack.question_for_phase(phase)
    return q if q is not None else PHASE_QUESTIONS.get(phase, "")


def _samples_for_phase(pack: Any, phase: Phase) -> dict[str, str]:
    s = pack.samples_for_phase(phase)
    return s if s else SAMPLE_ANSWERS.get(phase, {})


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return _UI.read_text(encoding="utf-8")


@app.get("/parent-dashboard", response_class=HTMLResponse)
async def parent_dashboard() -> str:
    return _PARENT_UI.read_text(encoding="utf-8")


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "grading": "live-claude" if _is_live else "offline-heuristic",
        "vision": "live-azure-foundry" if _vision_client is not None else "not-configured",
        "packs_loaded": _registry.list_ids(),
        "default_pack": DEFAULT_PACK_ID,
    }


@app.get("/api/packs")
async def list_packs() -> dict[str, Any]:
    """Catalogue of all loaded curriculum packs."""
    return {"packs": _registry.catalogue(), "default": DEFAULT_PACK_ID}


@app.get("/api/packs/{pack_id}")
async def get_pack(pack_id: str) -> dict[str, Any]:
    """Full detail for one pack."""
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    return {
        "pack_id": pack.pack_id,
        "title": pack.title or pack.pack_id,
        "description": pack.description,
        "subject": pack.subject,
        "level": pack.level,
        "cluster": pack.cluster,
        "credential_schema": pack.credential_schema,
        "bands": [
            {"code": b.code, "name": b.name, "ordinal": b.ordinal}
            for b in sorted(pack.band_definition.bands, key=lambda x: x.ordinal)
        ],
        "band_descriptors": pack.band_descriptors,
        "criteria": [c.model_dump() for c in pack.criteria],
        "num_exemplars": len(pack.exemplars),
        "num_gold_items": len(pack.gold_set),
        "source": pack.source,
        "last_updated": pack.last_updated,
    }


@app.post("/api/vision")
async def analyze_vision(
    image: UploadFile = File(...),
    prompt: str | None = Form(default=None),
) -> dict[str, str]:
    """Analyze an uploaded image with Azure Foundry GPT-5 Nano vision."""
    if _vision_client is None:
        raise HTTPException(status_code=503, detail="Azure Foundry vision is not configured")

    content_type = image.content_type or ""
    if content_type and not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="uploaded file must be an image")

    try:
        image_bytes = await image.read()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="could not read uploaded image") from exc
    finally:
        await image.close()

    if not image_bytes:
        raise HTTPException(status_code=400, detail="uploaded image is empty")

    text_prompt = prompt.strip() if prompt and prompt.strip() else VISION_DEFAULT_PROMPT
    image_base64 = base64.b64encode(image_bytes).decode("ascii")

    try:
        analysis = await _vision_client.complete_vision(
            system=VISION_SYSTEM_PROMPT,
            prompt=text_prompt,
            image_base64=image_base64,
            model=settings.azure_foundry_vision_model,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"vision analysis failed: {exc}") from exc

    return {"analysis": analysis, "model": settings.azure_foundry_vision_model}


@app.post("/api/session", response_model=StartResponse)
async def start_session(
    req: StartRequest,
    user: UserResponse = Depends(current_user),
) -> StartResponse:
    # Authenticated student id replaces the old hardcoded "student_a".
    student_id = user.id if user.role == "student" else req.student_id
    pack_id = req.pack_id or DEFAULT_PACK_ID
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    concept = pack.criteria[0].concept
    session = Session(
        student_id=student_id,
        concept_id=concept,
        pack=pack,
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
        pack_id=pack.pack_id,
        credential_schema=pack.credential_schema,
        concept_id=concept,
        phase=session.phase,
        question=_question_for_phase(pack, session.phase),
        sample_answers=_samples_for_phase(pack, session.phase),
    )


@app.post("/api/session/{session_id}/turn", response_model=TurnResponse)
async def submit_turn(session_id: str, req: TurnRequest) -> TurnResponse:
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="unknown session")
    pack = session.pack
    # Build the phase->question map from the pack (with legacy fallback).
    phases_in_play = {
        Phase.ANCHOR: _question_for_phase(pack, Phase.ANCHOR),
        Phase.STANDARD_PRACTICE: _question_for_phase(pack, Phase.STANDARD_PRACTICE),
        Phase.TRANSFER_CHALLENGE: _question_for_phase(pack, Phase.TRANSFER_CHALLENGE),
    }
    if session.phase not in phases_in_play:
        raise HTTPException(status_code=409, detail="session already complete")

    question = phases_in_play[session.phase]
    turn = await session.submit(question, req.answer)

    done = turn.next_phase not in phases_in_play
    if done:
        session.close()

    events = await _store.read_all(concept_id=session.concept_id, student_id=session.student_id)
    return TurnResponse(
        phase=turn.phase,
        band=turn.band_code,
        reasoning=turn.reasoning,
        next_phase=turn.next_phase,
        done=done,
        next_question=None if done else phases_in_play.get(turn.next_phase),
        sample_answers=None if done else _samples_for_phase(pack, turn.next_phase),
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
    # Use the default pack's concept clusters for the rollup mapping.
    default_pack = _registry.get(DEFAULT_PACK_ID)
    clusters = default_pack.concept_clusters() if default_pack else {}
    rollup = build_weekly_rollup(student_id, events, concept_clusters=clusters)
    return {"headline": rollup.headline(), **rollup.model_dump(mode="json")}


@app.get("/api/parent/{student_id}/digest", response_class=PlainTextResponse)
async def parent_digest_text(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),
) -> str:
    """Preview the Saturday digest (plain text) for this student. Parents only."""
    events = await _store.read_all(student_id=student_id)
    default_pack = _registry.get(DEFAULT_PACK_ID)
    clusters = default_pack.concept_clusters() if default_pack else {}
    rollup = build_weekly_rollup(student_id, events, concept_clusters=clusters)
    return render_text(rollup)


@app.get("/api/parent/{student_id}/digest.html", response_class=HTMLResponse)
async def parent_digest_html(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),
) -> str:
    """Preview the Saturday digest (HTML email body) for this student. Parents only."""
    events = await _store.read_all(student_id=student_id)
    default_pack = _registry.get(DEFAULT_PACK_ID)
    clusters = default_pack.concept_clusters() if default_pack else {}
    rollup = build_weekly_rollup(student_id, events, concept_clusters=clusters)
    return render_html(rollup)
