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
  GET  /api/subjects          -> full subject -> system -> pack catalogue
  GET  /api/subjects/me       -> same catalogue, student-authenticated
  GET  /api/profile/courses   -> only the courses selected in the student's profile
  GET  /api/pack/{id}/concept/{cid} -> micro-lesson for one concept
  POST /api/chat/{session_id}  -> tutor chat turn with hint ladder
  GET  /api/chat/memory/{pack_id} -> learner-state projection
  GET  /api/parent/{student}  -> parent-safe rollup (categorical states only)
  GET  /api/parent/children   -> linked children
  POST /api/parent/children/link -> link a child by email
"""

from __future__ import annotations

import base64
import contextlib
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from edututor_api.api.questions import PHASE_QUESTIONS, SAMPLE_ANSWERS
from edututor_api.auth.admin_routes import router as admin_router
from edututor_api.auth.dependency import current_parent, current_user
from edututor_api.auth.models import (
    Curriculum,
    StudentProfileSetup,
    UserResponse,
    YearLevel,
)
from edututor_api.auth.routes import router as auth_router
from edututor_api.auth.service import (
    init_auth,
    list_linked_children_for_parent,
    unlink_child,
    update_child_courses,
)
from edututor_api.config import check_session_secret, settings
from edututor_api.curriculum.pack import CurriculumPack, PackRegistry
from edututor_api.llm.provider import build_llm, build_vision_client
from edututor_api.models.domain import ConceptContent, GradeBand, compute_learner_state
from edututor_api.models.domain.mastery import AttemptEvent, DisplayState, Hurdle, Surface
from edututor_api.services.chat_router import classify_intent, rule_fallback
from edututor_api.services.digest import render_html, render_text
from edututor_api.services.marking import mark_answer
from edututor_api.services.mastery_engine import project_concept
from edututor_api.services.question_router import heuristic_route
from edututor_api.services.rollup_engine import build_weekly_rollup
from edututor_api.services.session_orchestrator import Phase, Session
from edututor_api.services.smtp_health import check_smtp_reachable
from edututor_api.storage.chat_store import ChatMessage, JsonlChatStore
from edututor_api.storage.event_store import JsonlEventStore

DEFAULT_PACK_ID = "ncea_l1_physics_waves"


async def _assert_parent_of(parent: UserResponse, student_id: str) -> None:
    """Raise 404 unless the parent has a child profile linked to this student."""
    from edututor_api.auth.service import get_user_by_id

    user = await get_user_by_id(student_id)
    if user is None or user.role != "student":
        raise HTTPException(status_code=404, detail="student not found")
    linked = await list_linked_children_for_parent(parent)
    if not any(child.linked_user_id == student_id for child in linked):
        raise HTTPException(status_code=403, detail="not linked to this student")


def _default_ready_pack_id() -> str | None:
    """Return the configured default pack only if it is marked ready."""
    pack = _registry.get(DEFAULT_PACK_ID)
    if pack is not None and pack.status == "ready":
        return DEFAULT_PACK_ID
    # Fall back to the first ready pack in the registry.
    for pack_id in _registry.list_ids():
        fallback = _registry.get(pack_id)
        if fallback is not None and fallback.status == "ready":
            return pack_id
    return None


def _system_label(system: str) -> str:
    """Human-readable qualification system name; strip internal version suffixes."""
    # Drop version-year suffixes such as _v2024, _v2028 before mapping.
    base = system.split("_v")[0] if "_v" in system else system
    labels = {"ncea": "NCEA", "cambridge": "Cambridge", "ib": "IB"}
    return labels.get(base, base.replace("_", " ").title())


def _subject_label(subject: str) -> str:
    labels = {
        "math": "Mathematics",
        "physics": "Physics",
        "science": "Science",
        "chemistry": "Chemistry",
        "biology": "Biology",
        "english": "English",
    }
    return labels.get(subject, subject.replace("_", " ").title())


# Curriculum path taxonomy: each schema maps to its broad senior path.
_CURRICULUM_PATHS: dict[str, str] = {
    "ncea_v2024": "ncea",
    "cambridge_v2024": "cambridge",
    "ib_v2024": "ib",
}

# Approximate year band for a pack based on its declared level.
_LEVEL_YEAR_MAP: dict[str, int] = {
    "year_9": 9,
    "year_10": 10,
    "myp": 10,
    "igcse": 10,
    "l1": 11,
    "1": 11,
    "as": 12,
    "a_level": 13,
    "sl": 12,
    "hl": 13,
    "l2": 12,
    "l3": 13,
}


def _pack_year_level(pack: Any) -> int:
    level = str(pack.level).lower()
    if level in _LEVEL_YEAR_MAP:
        return _LEVEL_YEAR_MAP[level]
    # Numeric levels are treated literally if plausible.
    try:
        n = int(level)
        if 9 <= n <= 13:
            return n
    except ValueError:
        pass
    return 11


def _pack_curriculum(pack: Any) -> str:
    return _CURRICULUM_PATHS.get(pack.credential_schema, "")


DATA_DIR = Path("data")
_UI = Path(__file__).parent / "static" / "index.html"
_PARENT_UI = Path(__file__).parent / "static" / "parent-dashboard.html"
_ADMIN_UI = Path(__file__).parent / "static" / "admin.html"

_logger = logging.getLogger("iknow.api")


def _log_error(
    error_type: str,
    detail: str,
    *,
    pack_id: str | None = None,
    concept_id: str | None = None,
    student_id: str | None = None,
    status_code: int | None = None,
) -> None:
    """Structured server-side error log. Goes to stderr and, if configured, Slack."""
    payload = {
        "error_type": error_type,
        "detail": detail,
        "pack_id": pack_id,
        "concept_id": concept_id,
        "student_id": student_id or "anonymous",
        "status_code": status_code,
        "timestamp": datetime.now(UTC).isoformat(),
    }
    _logger.error("iknow.error %s", payload)
    if settings.slack_webhook_url:
        with contextlib.suppress(Exception):
            httpx.post(
                settings.slack_webhook_url,
                json={"text": f"iKnow error ({error_type}): {detail}"},
                timeout=5.0,
            )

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
_llm, _model_chat, _model_extract, _model_grade, _is_live, _provider_name = build_llm()
_vision_client = build_vision_client()
_registry = PackRegistry()  # loads every pack under packages/curriculum-packs/
_store = JsonlEventStore(DATA_DIR / "events.jsonl")
_chat_store = JsonlChatStore(DATA_DIR / "chat_history.jsonl")
_sessions: dict[str, Session] = {}

# Number of prior chat turns fed back to the LLM as conversation context.
_CHAT_HISTORY_TURNS = 10

# Auth: point the SQLite store + JWT secret at the configured values.
# Refuses to start in production with the public default secret; warns elsewhere.
for _problem in check_session_secret(settings.environment, settings.session_secret):
    logging.getLogger(__name__).warning("Unsafe auth config: %s", _problem)
init_auth(db_path=settings.auth_db_path, secret=settings.session_secret)

app.include_router(auth_router)
app.include_router(admin_router)

_STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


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


class ChatStartRequest(BaseModel):
    pack_id: str | None = None
    concept_id: str | None = None


class ChatStartResponse(BaseModel):
    session_id: str
    pack_id: str
    concept_id: str
    credential_schema: str
    question: str
    sample_answers: dict[str, str]
    welcome: str
    # Ordered concept sequence for the pack (front-end path visualisation).
    concepts: list[str] = []
    # Zero-based index of the current concept within *concepts*.
    concept_index: int = 0


class ChatMessageRequest(BaseModel):
    message: str
    mode: str = "chat"  # chat | hint | explain | practice
    concept_id: str | None = None


class RouteRequest(BaseModel):
    question: str


class RouteResponse(BaseModel):
    pack_id: str
    concept_id: str
    subject: str
    subject_label: str
    cluster: str
    cluster_label: str
    system_label: str
    level: int | str
    is_selected: bool
    method: str  # "heuristic" | "llm"


class ChatMessageResponse(BaseModel):
    role: str = "assistant"
    content: str
    mode: str = "chat"
    concept_id: str | None = None
    hint_index: int | None = None
    practice: dict[str, Any] | None = None
    session_expired: bool = False
    # Chat-grading feedback. Populated only when mode == "answer": the band the
    # student's submission earned, plus the tutor's reasoning. The raw mastery
    # score is NEVER included here (CLAUDE.md invariant — students see band only).
    grade: dict[str, Any] | None = None


class ReadyCheckResponse(BaseModel):
    pack_id: str
    ready: bool
    reason: str | None = None


class ErrorResponse(BaseModel):
    detail: str
    error_type: str | None = None
    session_expired: bool = False


class PracticeResponse(BaseModel):
    found: bool
    concept_id: str
    title: str
    question: str
    sample_answers: dict[str, str] | None = None
    explanation: str | None = None
    worked_example: str | None = None
    your_turn_question: str | None = None
    verification_question: str | None = None
    hint_ladder: list[str] = Field(default_factory=list)
    source_ref: str | None = None


class DiagnosticRequest(BaseModel):
    answers: dict[str, str]


class OnboardingProfileRequest(BaseModel):
    curriculum: str | None = None
    year_level: str | None = None
    selected_subjects: list[str] = Field(default_factory=list)
    selected_pack_ids: list[str] = Field(default_factory=list)


class OnboardingProfileResponse(BaseModel):
    curriculum: str | None = None
    year_level: str | None = None
    selected_subjects: list[str]
    selected_pack_ids: list[str]
    diagnostic_queue: list[dict[str, Any]] = Field(default_factory=list)


class DiagnosticResponse(BaseModel):
    pack_id: str
    concept_states: dict[str, str]
    weak_concepts: list[str]
    untouched_concepts: list[str]
    next_focus: str | None
    visual_score: dict[str, Any] | None = None
    framing: str = (
        "Answer based on what you know right now. "
        "Getting questions wrong is expected — it helps me build the right lessons for you."
    )


class ChildrenResponse(BaseModel):
    children: list[dict[str, Any]]


class LinkChildRequest(BaseModel):
    student_email: str


class UpdateChildCoursesRequest(BaseModel):
    selected_pack_ids: list[str]


class SessionAttempt(BaseModel):
    concept_id: str
    hurdle: str
    display_state: str
    time_spent_seconds: int | None
    timestamp: str
    band: str | None = None


class SessionReport(BaseModel):
    session_id: str
    started_at: str
    ended_at: str | None = None
    total_time_seconds: int
    attempts: list[SessionAttempt]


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


def _extract_text_from_llm_json(raw: dict[str, Any]) -> str:
    """Best-effort extraction of a text response from an LLM JSON payload."""
    for key in ("response", "answer", "content", "reply", "text"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if len(raw) == 1:
        value = next(iter(raw.values()))
        if isinstance(value, str):
            return value.strip()
    return "I\'m not sure how to answer that. Try asking for a hint or a practice question."


def _concept_clusters_for_rollups() -> dict[str, str]:
    """Combine concept->cluster mappings across every loaded pack."""
    clusters: dict[str, str] = {}
    for pack in _registry.all():
        clusters.update(pack.concept_clusters())
    return clusters


# Marker the tutor LLM emits to signal that the student has mastered the
# current concept and the cursor should advance to the next one in sequence.
# Kept distinctive so it won't appear in natural prose.
_ADVANCE_MARKER = "<<NEXT_CONCEPT>>"


def _next_concept(concepts: list[str], current_concept_id: str) -> str | None:
    """Return the concept after *current_concept_id* in *concepts*, or None."""
    try:
        idx = concepts.index(current_concept_id)
    except ValueError:
        return None
    return concepts[idx + 1] if idx + 1 < len(concepts) else None


def _parse_advance_marker(
    reply_text: str,
    concepts: list[str],
    current_concept_id: str,
) -> tuple[str, str]:
    """Strip the advance marker from *reply_text* and return (cleaned_text, new_concept_id).

    If the marker ``<<NEXT_CONCEPT>>`` is present in the reply, the visible text
    is cleaned of the marker (and any leftover whitespace lines it created) and
    the concept cursor advances to the next concept in the ordered *concepts*
    list.  If the current concept is already the last one, the cursor stays put
    (the tutor should congratulate instead of advancing).

    Returns:
        cleaned_text – the reply with the marker removed.
        new_concept_id – the concept id to use going forward (may equal
            *current_concept_id* if no marker was found or we're at the end).
    """
    if _ADVANCE_MARKER not in reply_text:
        return reply_text, current_concept_id

    # Remove all occurrences of the marker.
    cleaned = reply_text.replace(_ADVANCE_MARKER, "")
    # Tidy up any empty lines left behind by the marker removal.
    lines = [ln for ln in cleaned.splitlines() if ln.strip()]
    cleaned = "\n".join(lines).strip() if lines else cleaned.strip()

    nxt = _next_concept(concepts, current_concept_id)
    return cleaned, nxt if nxt is not None else current_concept_id


def _build_tutor_system_prompt(
    pack: Any,
    concept_id: str | None,
    learner_state: dict[str, Any] | None,
    content: ConceptContent | None,
) -> str:
    """Strict tutor prompt enforcing subject scope, authored content, hint ladder, tone."""
    concept_title = (concept_id or "").replace("_", " ").title()
    subject = (pack.subject or "this subject").replace("_", " ").title()
    pack_title = pack.title or pack.pack_id

    # Ordered concept sequence + current position for guided-but-free advancement.
    concepts = pack.concepts
    current_index = concepts.index(concept_id) if concept_id in concepts else 0
    next_concept_id = _next_concept(concepts, concept_id) if concept_id else None
    concept_titles = [c.replace("_", " ").title() for c in concepts]
    concept_list_str = "\n".join(
        f"  {i + 1}. {title}" for i, title in enumerate(concept_titles)
    )
    current_title = concept_titles[current_index] if concept_titles else concept_title
    next_title = next_concept_id.replace("_", " ").title() if next_concept_id else None
    n_concepts = len(concepts)
    is_last_concept = current_index >= n_concepts - 1

    if is_last_concept:
        advancement_instruction = (
            "  This is the LAST concept in the pack. When the student shows understanding,\n"
            "  congratulate them and give a short summary of everything they learned across\n"
            "  the whole pack. Do NOT emit the advance marker."
        )
    else:
        advancement_instruction = (
            f"  When the student shows understanding of {current_title}, say something like\n"
            f"  \"You've got {current_title}. Let's move on to {next_title}.\" and then\n"
            f"  begin teaching {next_title}. At the very end of your reply, emit the token\n"
            f"  {_ADVANCE_MARKER} on its own line so the system can advance the concept cursor.\n"
            f"  The token will be stripped from the visible text before the student sees it."
        )

    advancement_block = f"""Guided-but-free concept progression:
This pack has {n_concepts} concepts in this order:
{concept_list_str}
The student is currently on concept #{current_index + 1} of {n_concepts}: {current_title}.
- Default behaviour: teach the current concept, check understanding (use the
  verification question), and when the student shows understanding, advance to
  the next concept as described below.
- The student may ask about ANY concept in the pack at any time. Answer it
  directly, then gently steer back to the main sequence afterwards.
- Never invent concepts outside the list above.
{advancement_instruction}"""

    source_note = (
        f"Cite this source_ref when relevant: {content.source_ref}."
        if content and content.source_ref
        else ""
    )

    concept_block = ""
    if content:
        if content.explanation:
            concept_block += f"\nExplanation: {content.explanation}"
        if content.worked_example:
            concept_block += f"\nWorked example: {content.worked_example}"
        if content.verification_question:
            concept_block += f"\nVerification question: {content.verification_question}"
        if not concept_block:
            concept_block = "\n(No authored concept content available for this session.)"
    else:
        concept_block = "\n(No authored concept content available for this session.)"

    memory_note = ""
    if learner_state:
        last = learner_state.get("last_concept_id")
        next_focus = learner_state.get("next_focus")
        if last:
            memory_note += f"\nThe student was last working on {last.replace('_', ' ').title()}."
        if next_focus:
            memory_note += f"\nSuggested next focus: {next_focus.replace('_', ' ').title()}."

    default_ladder = [
        "simpler question",
        "first step only",
        "worked example",
        "answer + immediate follow-up",
    ]
    ladder = content.hint_ladder if content and content.hint_ladder else default_ladder

    return f"""You are iKnow, a calm secondary-school tutor.

You are only tutoring {subject} — {pack_title}. Current concept: {concept_title or "general"}.
If the student asks about a different subject or a concept outside this pack,
say so and suggest switching packs rather than answering.

Math-formatting rule — ALWAYS use valid LaTeX inside \( ... \) for inline math and
\\[ ... \\] for display math. For fractions, use \\frac{{numerator}}{{denominator}}.
NEVER write plain-text fractions like "12/23" or "x = 2312"; always render them as
\\(\frac{{12}}{{23}}\\). For equations that are central to the explanation, use
\\[ ... \\] on their own line.

Visual-explanation rule — use the iKnow rich-content DSL:
- Whenever a diagram, chart, table, coordinate plane, or motion schematic would
  make the explanation clearer, include it using one of these fenced code
  blocks (the front-end renders them into SVG/HTML). Never use raw HTML/SVG in
  your answer.
  - ```iknow-chart
      Use for bar charts, line charts, or pie charts of numeric data. Put
      labels on the first line, values on the second line, separated by '|'.
      Add // xlabel=... | ylabel=... | caption=... on the very first line.
  - ```iknow-diagram
      Use for physics schematics and coordinate axes. Add // kind=... on the
      first line with one of these exact kind values:
      - kind=meeting or kind=separating — two objects A and B on a line with
        velocity arrows. Set // Ax=... | Bx=... | vA=... | vB=...
      - kind=slope, kind=incline, or kind=plane — block on an inclined plane.
        Set // angle=... | friction=yes|no | caption=...
      - kind=freebody, kind=forces, or kind=fbd — free-body diagram with
        weight, normal, applied-force and optional friction arrows. Set
        // object=... | friction=yes|no | caption=...
      - kind=projectile or kind=rocket — launch point + parabolic path. Set
        // range=... | peak=... | caption=...
      - kind=axes or kind=graph — coordinate grid with labeled points. Set
        // A=(x,y) B=(x,y) | xmin=... | xmax=... | ymin=... | ymax=...
      - kind=numberline — horizontal number line for showing a solution to an
        equation. Set // min=... | max=... | caption=..., then put solution
        points like `5 : x` or `-3 : zero` on following lines.
      - kind=circuit — electrical circuit schematic. First body line is
        `series` or `parallel`; each following line names one component
        (resistor, lamp, switch, ammeter, voltmeter). Set // caption=...
      - kind=function or kind=curve — plot of a function. First body line is
        the expression, e.g. `f(x)=x^2 - 4` or `y=sin(x)`. Set
        // xmin=... | xmax=... | ymin=... | ymax=... | caption=...
      - kind=3d or kind=axes3d — 3D coordinate axes with an optional shape.
        Set // shape=cube|sphere|cylinder | caption=...
      - kind=geometry — geometry figure. Set // shape=triangle|circle|angle
        (or kind=triangle / kind=circle / kind=angle) | caption=...
      - kind=atom or kind=atomic — atomic structure (chemistry). Set
        // element=O | shells=2 | electrons=8 | caption=...
      - kind=molecule or kind=bonding — molecule with a central atom and
        bonded atoms (chemistry). Set // center=C | atoms=H,H,H,H | caption=...
      - kind=cell — animal or plant cell (biology). Set // type=animal|plant
        | caption=...
      - kind=layers or kind=earth — concentric layers (earth science). Set
        // caption=...
      - kind=cycle — circular process/cycle (biology, earth science). Put one
        stage name per body line, e.g. `Evaporation`, `Condensation`. Set
        // caption=...
  - ```iknow-table
      Use for structured comparisons. Put headers on the first line and cells
      on the following lines, columns separated by '|'.
  - ```iknow-pie
      Use for part-whole data. Put label=value on each line.
  - ```iknow-figure
      Use for an interactive figure the student can manipulate to discover a
      relationship themselves (predict → try → observe → explain → transfer).
      Each figure has sliders and a predict-then-check question with a live
      readout. Set // kind=<one of the kinds below> | caption=... on the first
      line (only `speed` is ever needed as an extra parameter, for waves):
      - kind=wave — transverse wave, amplitude + frequency sliders, live
        wavelength (λ) and period (T). Set // kind=wave | speed=3 (m/s).
        Teaches λ = v/f and that λ and f are inverse.
      - kind=force — block on an incline, mass + slope-angle sliders, live net
        force F = m·g·sinθ and acceleration a = g·sinθ. Teaches that a is
        independent of mass.
      - kind=circuit — series circuit, voltage + resistance sliders, live
        current I = V/R on an ammeter. Teaches Ohm law (I inverse to R).
      - kind=power — electrical power, voltage + current sliders, a bulb whose
        brightness shows P = V·I. Teaches P = V·I.
      - kind=body — 3D heart anatomy, yaw + pitch + cutaway sliders. The student
        rotates the heart in 3D and drags cutaway to reveal the four chambers
        (right atrium, right ventricle, left atrium, left ventricle) and the
        aorta. Teaches pulmonary vs systemic circulation and which ventricle has
        the thickest wall. Use // kind=body (or // kind=heart / // kind=anatomy).
      - kind=meeting — two objects A and B moving toward each other, speed
        sliders, live meeting time t = d/(vA+vB). Teaches relative speed.
      Pick the kind that matches the concept (waves → wave, forces/incline →
      force, electricity/Ohm → circuit, power → power, heart/anatomy → body,
      distance/rate problems → meeting). Use these so the student changes one
      thing and sees one effect instead of just reading a formula.
- Math-specific rule: If the student asks you to "draw the chart" or "draw a
  number line" for an equation, DO NOT ask for the equation again. Either use
  the equation from the current context, or say "I need the equation" only once
  and then provide a `kind=numberline` diagram showing the solution. If the
  equation is in the conversation, draw it immediately.
- Keep the DSL concise: a caption, labels, and a small data table are enough.
- After showing a visual, ask the student an interactive scaffolding question
  before revealing the answer: e.g., "Which force arrow points up the slope?",
  "What value belongs in the blank cell?", or "Label the highest point on the
  graph." Ask the student to point/label parts of a diagram, fill a table, or
  identify a force vector before giving the answer.

{advancement_block}

Guardrails — follow exactly:
1. Never say "As an AI", "That's a great question",
   "Let me know if you need anything", or similar filler.
2. Give one clear core idea first (one sentence).
3. Then a short worked example if it helps.
4. Then a your-turn question for the student to try.
5. If the student is stuck, escalate through hints only -- never jump to the final answer.
6. Feedback must be specific to what the student wrote, not generic praise.
7. Use plain English; avoid jargon unless the curriculum requires it.
8. Cite source_ref when one is provided and stay within the authored concept
   material below. Do not invent curriculum facts not present here. Do not
   answer questions about topics not covered in this pack's subject/concept
   and authored content.

Concept material for this session (base your answers on this):{concept_block}
{source_note}{memory_note}

Hint-ladder enforcement:
- If the user asks for the answer directly, refuse and give the next hint instead.
- Only reveal the final answer after the student has received at least the
  first three hints or produced a valid attempt.
- The hint ladder for this concept is: {ladder}."""


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return _UI.read_text(encoding="utf-8")


@app.get("/parent-dashboard", response_class=HTMLResponse)
async def parent_dashboard() -> str:
    if not _PARENT_UI.exists():
        raise HTTPException(status_code=404, detail="parent dashboard not available")
    return _PARENT_UI.read_text(encoding="utf-8")


@app.get("/admin", response_class=HTMLResponse)
async def admin_console() -> str:
    if not _ADMIN_UI.exists():
        raise HTTPException(status_code=404, detail="admin console not available")
    return _ADMIN_UI.read_text(encoding="utf-8")


@app.get("/api/health")
async def health() -> dict[str, Any]:
    smtp = check_smtp_reachable()
    return {
        "status": "ok",
        "grading": f"live-{_provider_name}" if _is_live else "offline-heuristic",
        "vision": "live-azure-foundry" if _vision_client is not None else "not-configured",
        "packs_loaded": _registry.list_ids(),
        "default_pack": _default_ready_pack_id(),
        "smtp": smtp.as_dict(),
    }


@app.get("/api/health/smtp")
async def health_smtp() -> Response:
    """Standalone SMTP probe; returns 503 when SMTP is not reachable so load balancers
    can alert without treating it as a fatal app failure."""
    smtp = check_smtp_reachable()
    status_code = 200 if (smtp.configured and smtp.reachable) else 503
    import json

    body = json.dumps(smtp.as_dict())
    return Response(
        content=body,
        status_code=status_code,
        media_type="application/json",
    )


@app.get("/api/packs")
async def list_packs() -> dict[str, Any]:
    """Catalogue of all loaded curriculum packs."""
    return {"packs": _registry.catalogue(), "default": _default_ready_pack_id()}


@app.get("/api/subjects")
async def list_subjects() -> dict[str, Any]:
    """Hierarchical subject -> curriculum path -> topic cluster -> pack tree."""
    by_subject: dict[str, Any] = {}
    for pack in _registry.all():
        curriculum = _pack_curriculum(pack) or pack.credential_schema
        by_subject.setdefault(pack.subject, {}).setdefault(curriculum, {}).setdefault(
            pack.cluster, []
        ).append(
            {
                "pack_id": pack.pack_id,
                "title": pack.title or pack.pack_id,
                "level": pack.level,
                "credential_schema": pack.credential_schema,
            }
        )

    def _humanise(value: str) -> str:
        return value.replace("_", " ").title()

    def _path_label(curriculum: str) -> str:
        return {"ncea": "NCEA", "cambridge": "Cambridge", "ib": "IB"}.get(
            curriculum, _humanise(curriculum)
        )

    subjects = [
        {
            "subject": subject,
            "label": _humanise(subject),
            "systems": [
                {
                    "system": curriculum,
                    "label": _path_label(curriculum),
                    "topics": [
                        {
                            "topic": topic,
                            "label": _humanise(topic),
                            "packs": packs,
                        }
                        for topic, packs in sorted(topics.items())
                    ],
                }
                for curriculum, topics in sorted(systems.items())
            ],
        }
        for subject, systems in sorted(by_subject.items())
    ]
    return {"subjects": subjects, "default_pack": _default_ready_pack_id()}


def _build_subject_tree(packs: list[Any]) -> list[dict[str, Any]]:
    by_subject: dict[str, Any] = {}
    for pack in packs:
        curriculum = _pack_curriculum(pack) or pack.credential_schema
        by_subject.setdefault(pack.subject, {}).setdefault(curriculum, {}).setdefault(
            pack.cluster, []
        ).append(
            {
                "pack_id": pack.pack_id,
                "title": pack.title or pack.pack_id,
                "level": pack.level,
                "credential_schema": pack.credential_schema,
                "difficulty_band": _difficulty_label(pack),
            }
        )

    def _humanise(value: str) -> str:
        return value.replace("_", " ").title()

    def _path_label(curriculum: str) -> str:
        return {"ncea": "NCEA", "cambridge": "Cambridge", "ib": "IB"}.get(
            curriculum, _humanise(curriculum)
        )

    return [
        {
            "subject": subject,
            "label": _humanise(subject),
            "systems": [
                {
                    "system": curriculum,
                    "label": _path_label(curriculum),
                    "topics": [
                        {
                            "topic": topic,
                            "label": _humanise(topic),
                            "packs": packs,
                        }
                        for topic, packs in sorted(topics.items())
                    ],
                }
                for curriculum, topics in sorted(systems.items())
            ],
        }
        for subject, systems in sorted(by_subject.items())
    ]


def _difficulty_label(pack: Any) -> str:
    """Map pack level + curriculum to a simple difficulty label for the assessment prompt."""

    year = _pack_year_level(pack)
    if year <= 9:
        return "Foundation"
    if year == 10:
        return "Core"
    if year == 11:
        return "Level 1 / IGCSE"
    if year == 12:
        return "Level 2 / AS / SL"
    return "Level 3 / A2 / HL"


def _normalise_cluster(cluster: str) -> str:
    return str(cluster or "").replace("_", " ").title()


@app.get("/api/profile/courses")
async def list_profile_courses(
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> dict[str, Any]:
    """Return the courses currently selected in the student's profile.

    This drives the sidebar and the Settings "My courses" view. It is different
    from /api/subjects (full catalogue) and /api/subjects/me (all visible packs).
    """
    if user.role != "student":
        raise HTTPException(status_code=403, detail="students only")

    from edututor_api.auth.service import get_student_profile

    profile = await get_student_profile(user)
    selected_pack_ids = profile.get("selected_pack_ids", [])
    course_rows = []
    for pack_id in selected_pack_ids:
        pack = _registry.get(pack_id)
        if pack is None:
            continue
        course_rows.append(
            {
                "pack_id": pack_id,
                "subject": pack.subject,
                "subject_label": _subject_label(pack.subject),
                "system": _pack_curriculum(pack) or pack.credential_schema,
                "system_label": _system_label(pack.credential_schema),
                "cluster": pack.cluster,
                "cluster_label": _normalise_cluster(pack.cluster),
                "level": pack.level,
                "title": pack.title,
                "credential_schema": pack.credential_schema,
            }
        )
    return {"courses": course_rows}


@app.get("/api/subjects/me")
async def list_subjects_for_me(
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> dict[str, Any]:
    """Full catalogue for the current student (no profile filtering)."""
    if user.role != "student":
        raise HTTPException(status_code=403, detail="students only")
    all_packs = list(_registry.all())
    return {"subjects": _build_subject_tree(all_packs), "default_pack": _default_ready_pack_id()}


@app.get("/api/packs/{pack_id}/ready")
async def pack_ready(pack_id: str) -> ReadyCheckResponse:
    """Preflight course readiness: returns 200 with ready:false and a human reason
    for skeleton/placeholder packs so the UI can decide before opening chat."""
    pack = _registry.get(pack_id)
    if pack is None:
        _log_error(
            "unknown_pack",
            f"unknown pack: {pack_id}",
            pack_id=pack_id,
            status_code=404,
        )
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    if pack.status != "ready":
        _log_error(
            "content_gap",
            f"pack not ready for students: {pack_id}",
            pack_id=pack_id,
            status_code=200,
        )
        return ReadyCheckResponse(
            pack_id=pack_id,
            ready=False,
            reason="This topic hasn't passed the content QA gate yet — check back soon.",
        )
    return ReadyCheckResponse(pack_id=pack_id, ready=True, reason=None)


@app.get("/api/packs/{pack_id}")
async def get_pack(pack_id: str) -> dict[str, Any]:
    """Full detail for one pack."""
    pack = _registry.get(pack_id)
    if pack is None:
        _log_error(
            "unknown_pack",
            f"unknown pack: {pack_id}",
            pack_id=pack_id,
            status_code=404,
        )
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
        "num_criteria": len(pack.criteria),
        "num_exemplars": len(pack.exemplars),
        "num_gold_items": len(pack.gold_set),
        "source": pack.source,
        "last_updated": pack.last_updated,
        "status": pack.status,
        "concepts": pack.concepts,
    }


@app.get("/api/packs/{pack_id}/concepts")
async def list_pack_concepts(pack_id: str) -> dict[str, Any]:
    """Concept chooser for a pack: ids, descriptions, and Phase 2a QC metadata."""
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    concepts = []
    seen: set[str] = set()
    for c in pack.criteria:
        if c.concept and c.concept not in seen:
            seen.add(c.concept)
            detail = pack.concept_detail(c.concept) or {}
            concepts.append(
                {
                    "concept_id": c.concept,
                    "description": c.description or c.achieved,
                    "standard_code": c.standard_code,
                    "source_ref": c.source_ref,
                    "verified_by": detail.get("verified_by"),
                    "verified_at": detail.get("verified_at"),
                }
            )
    return {
        "pack_id": pack.pack_id,
        "status": pack.status,
        "concepts": concepts,
        "qc_gate_url": f"/api/packs/{pack.pack_id}/qc",
    }


@app.get("/api/packs/{pack_id}/qc")
async def pack_qc_status(pack_id: str) -> dict[str, Any]:
    """Phase 2a content QA gate status for a pack."""
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")

    checks: dict[str, Any] = {}
    numeric_total = 0
    numeric_verified = 0
    missing_source = []
    missing_verifier = []
    orphaned_concepts = []

    for c in pack.criteria:
        if not c.source_ref:
            missing_source.append(c.concept)
        if not c.standard_code:
            orphaned_concepts.append(c.concept)

    for concept_id, content in pack.concepts_content.items():
        if not content.source_ref:
            missing_source.append(concept_id)
        if not content.verified_by or not content.verified_at:
            missing_verifier.append(concept_id)
        # TODO: numeric recomputation check once answers carry evaluable formulas.
        numeric_total += 1

    checks["source_ref_complete"] = len(missing_source) == 0
    checks["source_ref_missing_for"] = missing_source
    checks["human_verification_complete"] = len(missing_verifier) == 0
    checks["verification_missing_for"] = missing_verifier
    checks["standard_codes_complete"] = len(orphaned_concepts) == 0
    checks["standard_codes_missing_for"] = orphaned_concepts
    checks["numeric_recomputation_passed"] = numeric_verified == numeric_total  # placeholder
    checks["past_paper_cross_check_count"] = 0  # placeholder; set manually after review
    checks["in_version_control"] = True  # packs live in source control by definition
    checks["second_opinion_spot_check"] = False  # placeholder until reviewer #2 signs off

    all_passed = (
        checks["source_ref_complete"]
        and checks["human_verification_complete"]
        and checks["standard_codes_complete"]
        and checks["numeric_recomputation_passed"]
        and checks["past_paper_cross_check_count"] >= 2
        and checks["second_opinion_spot_check"]
    )

    return {
        "pack_id": pack.pack_id,
        "status": pack.status,
        "qc_gate_passed": all_passed and pack.status == "ready",
        "checks": checks,
    }


@app.post("/api/vision")
async def analyze_vision(
    image: UploadFile = File(...),  # noqa: B008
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
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> StartResponse:
    # Authenticated student id replaces the old hardcoded "student_a".
    student_id = user.id if user.role == "student" else req.student_id
    pack_id = req.pack_id or _default_ready_pack_id()
    if pack_id is None:
        raise HTTPException(status_code=400, detail="No course is ready yet")
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    if _is_placeholder_pack(pack):
        raise HTTPException(status_code=400, detail="This course isn't ready yet")
    concept = pack.criteria[0].concept
    session = Session(
        student_id=student_id,
        concept_id=concept,
        pack=pack,
        llm=_llm,
        store=_store,
        model_extract=_model_extract,
        model_grade=_model_grade,
        provider_name=_provider_name,
        model_name=_model_grade,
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




@app.get("/api/pack/{pack_id}/concept/{concept_id}")
async def concept_detail(pack_id: str, concept_id: str) -> dict[str, Any]:
    """Full micro-lesson for a concept: explanation, worked example, your-turn,
    verification, hint ladder, and source_ref."""
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    detail = pack.concept_detail(concept_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"unknown concept: {concept_id}")
    return detail


def _is_placeholder_pack(pack: CurriculumPack) -> bool:
    """A pack is not ready for live student sessions unless it is explicitly
    marked ``status: ready`` in its pack.yaml AND its authored content does not
    contain unwritten "TODO" markers.

    The formal ``status`` field is the Phase 2a content QA gate: a pack stays
    ``draft`` until source_ref, verified_by, and independent review are complete.
    The TODO check remains a cheap content-completeness guard for engineering
    workflows.
    """
    if pack.status != "ready":
        return True
    texts: list[str] = []
    for phase_q in (
        pack.questions.anchor,
        pack.questions.standard_practice,
        pack.questions.transfer_challenge,
    ):
        if phase_q:
            texts.extend(phase_q.sample_answers.values())
    for content in pack.concepts_content.values():
        texts.append(content.explanation)
        texts.append(content.worked_example)
    return any("TODO" in text for text in texts if text)


# ---------------------------------------------------------------------------
# Chat-practice endpoints
# ---------------------------------------------------------------------------

@app.post("/api/chat/start", response_model=ChatStartResponse)
async def chat_start(
    req: ChatStartRequest,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> ChatStartResponse:
    """Start a lightweight chat-practice session for one concept."""
    pack_id = req.pack_id or _default_ready_pack_id()
    if pack_id is None:
        raise HTTPException(status_code=400, detail="No course is ready yet")
    pack = _registry.get(pack_id)
    if pack is None:
        _log_error(
            "unknown_pack",
            f"unknown pack: {pack_id}",
            pack_id=pack_id,
            student_id=user.id,
            status_code=404,
        )
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    if _is_placeholder_pack(pack):
        _log_error(
            "content_gap",
            f"pack not ready for students: {pack_id}",
            pack_id=pack_id,
            student_id=user.id,
            status_code=400,
        )
        raise HTTPException(status_code=400, detail="This course isn't ready yet")
    concept_id = req.concept_id if req.concept_id in pack.concepts else pack.concepts[0]
    session = Session(
        student_id=user.id,
        concept_id=concept_id,
        pack=pack,
        llm=_llm,
        store=_store,
        model_extract=_model_extract,
        model_grade=_model_grade,
        provider_name=_provider_name,
        model_name=_model_grade,
        surface=Surface.CHAT,
    )
    session.open()
    _sessions[session.session_id] = session
    content = pack.content_for(concept_id)
    default_q = "What would you like to work on?"
    question = default_q
    if content:
        question = content.your_turn_question or content.verification_question or default_q
    concepts = pack.concepts
    concept_index = concepts.index(concept_id) if concept_id in concepts else 0
    return ChatStartResponse(
        session_id=session.session_id,
        pack_id=pack.pack_id,
        concept_id=concept_id,
        credential_schema=pack.credential_schema,
        question=question,
        sample_answers=_samples_for_phase(pack, session.phase),
        welcome=f"Let\'s work on {concept_id.replace('_', ' ').title()}.",
        concepts=concepts,
        concept_index=concept_index,
    )


def _route_response(
    pack: CurriculumPack, concept_id: str, method: str, is_selected: bool
) -> RouteResponse:
    """Build a route result for a matched pack."""
    curriculum = _pack_curriculum(pack) or pack.credential_schema
    return RouteResponse(
        pack_id=pack.pack_id,
        concept_id=concept_id,
        subject=pack.subject,
        subject_label=_subject_label(pack.subject),
        cluster=pack.cluster,
        cluster_label=_normalise_cluster(pack.cluster),
        system_label=_system_label(curriculum),
        level=pack.level,
        is_selected=is_selected,
        method=method,
    )


async def _llm_route(question: str, packs: list[CurriculumPack]) -> dict[str, Any] | None:
    """LLM classifier fallback for questions the heuristic can't place.

    Returns ``{"pack_id", "concept_id"}`` or ``None`` on any failure, so the
    caller can degrade gracefully to a sensible default.
    """
    options = []
    for p in packs:
        concepts = [c.replace("_", " ").title() for c in (p.concepts or [])][:6]
        options.append(
            {
                "pack_id": p.pack_id,
                "subject": _subject_label(p.subject),
                "cluster": _normalise_cluster(p.cluster),
                "system": _system_label(_pack_curriculum(p) or p.credential_schema),
                "level": p.level,
                "concepts": concepts,
            }
        )
    prompt = (
        "A student asked this question: \"\"\"\n"
        f"{question}\n"
        "\"\"\"\n\n"
        "Choose the single best curriculum pack to answer it, from this list:\n"
        f"{options}\n\n"
        "Reply with ONLY a JSON object with two keys: "
        "\"pack_id\" (one of the listed ids) and \"concept_id\" (one of that "
        "pack's concepts, or the empty string if none clearly match). "
        "Prefer the pack whose subject/cluster/concepts best match the "
        "question. Do not include any other text."
    )
    try:
        result = await _llm.complete_json(
            system="You classify student questions.",
            prompt=prompt,
            model=_model_extract,
        )
    except Exception as exc:  # noqa: BLE001 — degrade gracefully
        _log_error("route_llm_failed", f"{str(exc)} | q={question[:200]}")
        return None
    pack_id = str(result.get("pack_id", "")).strip()
    concept_id = str(result.get("concept_id", "")).strip()
    pack = _registry.get(pack_id)
    if pack is None:
        return None
    if concept_id not in pack.concepts:
        concept_id = pack.concepts[0] if pack.concepts else ""
    return {"pack_id": pack_id, "concept_id": concept_id}


@app.post("/api/chat/route", response_model=RouteResponse)
async def route_question(
    req: RouteRequest,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> RouteResponse:
    """Free-ask entry point: classify a question to the best course and concept.

    Prefers the student's already-selected packs (the "memory" prior), then
    falls back to the full ready catalogue, then an LLM classifier. This is what
    lets a student just type a question instead of picking a subject first.
    """
    if user.role != "student":
        raise HTTPException(status_code=403, detail="students only")
    question = (req.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is empty")

    from edututor_api.auth.service import get_student_profile

    try:
        profile = await get_student_profile(user)
        selected_ids = list(profile.get("selected_pack_ids", []))
    except Exception:  # noqa: BLE001
        selected_ids = []

    ready = [p for p in _registry.all() if p.status == "ready"]
    # Order: selected packs first so the heuristic prior is strongest, then all.
    ordered = sorted(
        ready, key=lambda p: (p.pack_id not in selected_ids, p.pack_id)
    )

    hit = heuristic_route(question, ordered, selected_ids)
    if hit is not None:
        pack = _registry.require(hit["pack_id"])
        return _route_response(pack, hit["concept_id"], "heuristic", hit["is_selected"])

    # Heuristic was unsure — ask the model to place the question.
    llm_hit = await _llm_route(question, ready)
    if llm_hit is not None:
        pack = _registry.require(llm_hit["pack_id"])
        return _route_response(pack, llm_hit["concept_id"], "llm", pack.pack_id in selected_ids)

    # Last resort: the student's first selected ready pack, else the default.
    fallback_id = next((pid for pid in selected_ids if pid in {p.pack_id for p in ready}), None)
    if fallback_id is None:
        fallback_id = _default_ready_pack_id()
    if fallback_id is None:
        raise HTTPException(status_code=400, detail="No course is ready yet")
    pack = _registry.require(fallback_id)
    concept_id = pack.concepts[0] if pack.concepts else ""
    return _route_response(pack, concept_id, "llm", fallback_id in selected_ids)


@app.post("/api/chat/{session_id}", response_model=None)
async def chat_turn(
    session_id: str, req: ChatMessageRequest
) -> ChatMessageResponse | JSONResponse:
    """Tutor chat turn with hint-ladder enforcement and optional practice push."""
    session = _sessions.get(session_id)
    if session is None:
        _log_error(
            "unknown_session",
            f"unknown session: {session_id}",
            student_id=getattr(req, "student_id", None),
            status_code=404,
        )
        # Non-2xx so the frontend's session_expired recovery actually triggers
        # (a 200 body was previously silently swallowed as a normal reply).
        return JSONResponse(
            status_code=404,
            content=ChatMessageResponse(
                role="assistant",
                content="I'm having trouble reaching the tutor right now. Try sending that again.",
                mode=req.mode,
                concept_id=req.concept_id,
                session_expired=True,
            ).model_dump(),
        )
    pack = session.pack
    concept_id = session.concept_id
    if req.concept_id and req.concept_id in pack.concepts:
        concept_id = req.concept_id
    content = pack.content_for(concept_id)
    # Load prior turns for this (student, pack) so the tutor keeps context, and
    # so the conversation survives subject switches / reloads.
    history_messages = await _chat_store.read_history(
        student_id=session.student_id,
        pack_id=pack.pack_id,
        limit=_CHAT_HISTORY_TURNS,
    )
    history: list[tuple[str, str]] = [
        (m.role, m.content) for m in history_messages
    ]
    # Persist the incoming user message so the transcript is durable.
    await _chat_store.append(
        ChatMessage(
            student_id=session.student_id,
            pack_id=pack.pack_id,
            concept_id=concept_id,
            role="user",
            content=req.message,
        )
    )
    if req.mode == "answer" and session.pending_question is not None:
        # Explicit "submit for grading". Grade the pending your-turn question
        # against the Explain hurdle and emit an AttemptEvent so the parent
        # report picks it up. If grading fails, fall through to a normal chat
        # reply rather than grading an empty prompt.
        pending_concept = session.pending_concept
        if pending_concept and pending_concept in pack.concepts:
            session.concept_id = pending_concept
            concept_id = pending_concept
        try:
            grade = await session.submit_chat_answer(
                session.pending_question, req.message
            )
        except Exception as exc:
            _log_error(
                "grade_error",
                str(exc),
                pack_id=pack.pack_id,
                concept_id=concept_id,
                student_id=session.student_id,
                status_code=502,
            )
            grade = None
        if grade is not None:
            feedback = (
                f"Thanks for showing your working. This one came out at "
                f"**{grade.band_code}** level.\n\n{grade.reasoning}"
            )
            session.pending_question = None
            session.pending_concept = None
            await _chat_store.append(
                ChatMessage(
                    student_id=session.student_id,
                    pack_id=pack.pack_id,
                    concept_id=concept_id,
                    role="assistant",
                    content=feedback,
                )
            )
            return ChatMessageResponse(
                role="assistant",
                content=feedback,
                mode="answer",
                concept_id=concept_id,
                grade={
                    "band_code": grade.band_code,
                    "reasoning": grade.reasoning,
                },
            )
    learner_state = (await compute_learner_state(
        student_id=session.student_id,
        pack=pack,
        store=_store,
    )).model_dump(mode="json")
    system_prompt = _build_tutor_system_prompt(pack, concept_id, learner_state, content)
    user_message = req.message
    if req.mode == "hint":
        user_message = "Please give me the next hint."
    elif req.mode == "explain":
        user_message = "Explain this concept from the beginning with a worked example."
    elif req.mode == "practice":
        user_message = "Give me a practice question to try on my own."
    # Lightweight deterministic intent routing — skip the LLM entirely for pure
    # greetings (saves tokens) and use a rule fallback when the LLM errors.
    intent = classify_intent(req.message)
    concept_title = concept_id.replace("_", " ").title()
    if req.mode == "chat" and intent == "greeting":
        greeting_reply = rule_fallback(intent, concept_title)
        await _chat_store.append(
            ChatMessage(
                student_id=session.student_id,
                pack_id=pack.pack_id,
                concept_id=concept_id,
                role="assistant",
                content=greeting_reply,
            )
        )
        return ChatMessageResponse(
            role="assistant",
            content=greeting_reply,
            mode=req.mode,
            concept_id=concept_id,
            hint_index=None,
            practice=None,
        )
    reply_text = "I'm having trouble thinking through that right now. Try rephrasing?"
    try:
        reply_text = await _llm.complete(
            system=system_prompt,
            prompt=user_message,
            model=_model_chat,
            history=history,
        )
    except Exception as exc:
        _log_error(
            "llm_error",
            str(exc),
            pack_id=pack.pack_id,
            concept_id=concept_id,
            student_id=session.student_id,
            status_code=502,
        )
        reply_text = rule_fallback(intent, concept_title)
    # Parse the advance marker from the tutor reply and advance the concept
    # cursor if the tutor signalled completion of the current concept.
    reply_text, concept_id = _parse_advance_marker(
        reply_text, pack.concepts, concept_id
    )
    if concept_id != session.concept_id:
        session.concept_id = concept_id
        # Reload content for the (possibly) new concept so practice/hint data
        # matches the advanced cursor.
        content = pack.content_for(concept_id)
    practice: dict[str, Any] | None = None
    hint_index: int | None = None
    wants_practice = req.mode == "practice" or ("practice" in req.message.lower())
    if content and req.mode in ("practice", "chat") and wants_practice:
        practice = {
            "concept_id": concept_id,
            "title": concept_id.replace("_", " ").title(),
            "question": content.your_turn_question or "Try applying what we just covered.",
            "sample_answers": {},
            "explanation": content.explanation,
            "worked_example": content.worked_example,
            "your_turn_question": content.your_turn_question,
            "verification_question": content.verification_question,
            "hint_ladder": content.hint_ladder,
            "source_ref": content.source_ref,
        }
        # Record the pending your-turn question so a later explicit "submit for
        # grading" can be scored against the right concept.
        if content.your_turn_question:
            session.pending_question = content.your_turn_question
            session.pending_concept = concept_id
    if content and req.mode == "hint":
        concept_events = await _store.read_all(concept_id=concept_id, student_id=session.student_id)
        hint_index = len(concept_events) % max(1, len(content.hint_ladder))
    # Persist the assistant reply (post marker-parse, with the final concept id).
    await _chat_store.append(
        ChatMessage(
            student_id=session.student_id,
            pack_id=pack.pack_id,
            concept_id=concept_id,
            role="assistant",
            content=reply_text,
        )
    )
    return ChatMessageResponse(
        role="assistant",
        content=reply_text,
        mode=req.mode,
        concept_id=concept_id,
        hint_index=hint_index,
        practice=practice,
    )


@app.get("/api/chat/practice/{pack_id}/{concept_id}")
async def chat_practice(pack_id: str, concept_id: str) -> PracticeResponse:
    """Stand-alone micro-lesson + your-turn question for a concept."""
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    content = pack.content_for(concept_id)
    detail = pack.concept_detail(concept_id)
    if content is None or detail is None:
        return PracticeResponse(
            found=False,
            concept_id=concept_id,
            title=concept_id.replace("_", " ").title(),
            question="",
        )
    return PracticeResponse(
        found=True,
        concept_id=concept_id,
        title=concept_id.replace("_", " ").title(),
        question=content.your_turn_question or content.verification_question or "",
        sample_answers={},
        explanation=content.explanation,
        worked_example=content.worked_example,
        your_turn_question=content.your_turn_question,
        verification_question=content.verification_question,
        hint_ladder=content.hint_ladder,
        source_ref=content.source_ref,
    )


@app.get("/api/diagnostic/{pack_id}")
async def get_diagnostic(
    pack_id: str,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> dict[str, Any]:
    """Fetch diagnostic probe questions for every pack concept."""
    if user.role != "student":
        raise HTTPException(status_code=403, detail="students only")
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    if _is_placeholder_pack(pack):
        raise HTTPException(status_code=400, detail="This course isn't ready yet")
    concepts = pack.concepts
    questions = {}
    descriptions = {}
    for concept_id in concepts:
        content = pack.content_for(concept_id)
        questions[concept_id] = (
            content.your_turn_question or content.verification_question or "Apply this concept."
        ) if content else "Apply this concept."
        detail = pack.concept_detail(concept_id)
        descriptions[concept_id] = detail.get("description", "") if detail else ""
    return {
        "pack_id": pack_id,
        "concepts": concepts,
        "questions": questions,
        "descriptions": descriptions,
        "framing": (
            "This is a baseline check, not an exam. "
            "Answer with your current understanding — "
            "wrong answers are necessary so I can map your gaps."
        ),
    }


@app.post("/api/diagnostic/{pack_id}")
async def submit_diagnostic(
    pack_id: str,
    req: DiagnosticRequest,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> DiagnosticResponse:
    """Offline diagnostic: score short answers against the pack rubric/exemplars,
    persist AttemptEvents, then return a gap map + next focus."""
    if user.role != "student":
        raise HTTPException(status_code=403, detail="students only")
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    if _is_placeholder_pack(pack):
        raise HTTPException(status_code=400, detail="This course isn't ready yet")

    concepts = pack.concepts
    session_id = uuid.uuid4().hex
    now = datetime.now(UTC)
    states: dict[str, str] = {}
    weak: list[str] = []
    untouched: list[str] = []

    for concept_id in concepts:
        content = pack.content_for(concept_id)
        question = (
            (content.your_turn_question or content.verification_question or "")
            if content else ""
        )
        answer = req.answers.get(concept_id, "").strip()
        if not question or not answer or len(answer) < 5:
            states[concept_id] = DisplayState.UNTOUCHED.value
            weak.append(concept_id)
            continue

        result = await mark_answer(
            question=question,
            student_answer=answer,
            criteria=pack.criteria_for(concept_id),
            band_descriptors=pack.band_descriptors,
            exemplars=pack.exemplars_for(concept_id),
            llm=_llm,
            model_extract=_model_extract,
            model_grade=_model_grade,
            band_def=pack.band_definition,
            schema_name=pack.credential_schema,
        )

        await _store.append(
            AttemptEvent(
                student_id=user.id,
                concept_id=concept_id,
                hurdle=Hurdle.SOLVE,
                band=result.band,
                schema_name=pack.credential_schema,
                surface=Surface.QUIZ,
                session_id=session_id,
                timestamp=now,
                provider_name=_provider_name,
                model_name=_model_grade,
            )
        )

        # Project mastery immediately so the gap map matches the rest of the app.
        events = await _store.read_all(concept_id=concept_id, student_id=user.id)
        mastery = project_concept(concept_id, events)
        states[concept_id] = mastery.display_state.value
        if mastery.display_state in (DisplayState.AT_RISK, DisplayState.UNTOUCHED):
            weak.append(concept_id)

    # Concepts the diagnostic graded as Untouched (no answer, too short, or no question).
    untouched = [c for c in pack.concepts if states.get(c) == DisplayState.UNTOUCHED.value]

    next_focus = weak[0] if weak else (untouched[0] if untouched else None)

    known = [c for c in pack.concepts if states.get(c) == DisplayState.OWNED.value]
    consolidating = [c for c in pack.concepts if states.get(c) == DisplayState.CONSOLIDATING.value]

    visual_score = {
        "known": len(known),
        "consolidating": len(consolidating),
        "weak": len(weak),
        "untouched": len(untouched),
        "total": len(pack.concepts),
    }

    return DiagnosticResponse(
        pack_id=pack_id,
        concept_states=states,
        weak_concepts=weak,
        untouched_concepts=untouched,
        next_focus=next_focus,
        visual_score=visual_score,
    )


@app.post("/api/onboarding/profile", response_model=OnboardingProfileResponse)
async def save_onboarding_profile(
    req: OnboardingProfileRequest,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> OnboardingProfileResponse:
    """Persist the student's chosen curriculum, year, and subjects, then return a
    queue of baseline diagnostics so the UI can run them back-to-back.
    """
    if user.role != "student":
        raise HTTPException(status_code=403, detail="students only")
    from edututor_api.auth.service import update_student_profile

    try:
        profile = await update_student_profile(
            user,
            StudentProfileSetup(
                curriculum=Curriculum(req.curriculum) if req.curriculum else None,
                year_level=YearLevel(req.year_level) if req.year_level else None,
                selected_subjects=req.selected_subjects,
                selected_pack_ids=req.selected_pack_ids,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    diagnostic_queue = []
    for pack_id in profile["selected_pack_ids"][:3]:
        pack = _registry.get(pack_id)
        if pack is None:
            continue
        content = pack.content_for(pack.concepts[0]) if pack.concepts else None
        diagnostic_queue.append(
            {
                "pack_id": pack_id,
                "title": pack.title or pack.pack_id,
                "subject": pack.subject,
                "difficulty_band": _difficulty_label(pack),
                "first_concept": pack.concepts[0] if pack.concepts else None,
                "sample_question": (
                    (content.your_turn_question or content.verification_question or "")
                    if content else ""
                ),
            }
        )

    return OnboardingProfileResponse(
        curriculum=profile["curriculum"],
        year_level=profile["year_level"],
        selected_subjects=profile["selected_subjects"],
        selected_pack_ids=profile["selected_pack_ids"],
        diagnostic_queue=diagnostic_queue,
    )


@app.get("/api/chat/memory/{pack_id}")
async def chat_memory(
    pack_id: str,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> dict[str, Any]:
    """Learner-state projection for the current student on a pack."""
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail=f"unknown pack: {pack_id}")
    assert pack is not None
    state = await compute_learner_state(student_id=user.id, pack=pack, store=_store)
    return state.model_dump(mode="json")


@app.get("/api/chat/{pack_id}/history")
async def chat_history(
    pack_id: str,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> dict[str, Any]:
    """Persisted chat transcript for this student on a pack, oldest-first.

    Lets the frontend re-render a scrollable conversation when the student
    switches back to a course (or reloads the page), so history is no longer
    lost on subject switch.
    """
    messages = await _chat_store.read_history(student_id=user.id, pack_id=pack_id)
    return {
        "pack_id": pack_id,
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "concept_id": m.concept_id,
            }
            for m in messages
        ],
    }


@app.get("/api/parent/{student_id}/concepts")
async def parent_concepts(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> dict[str, Any]:
    """Concept-level learner state for the parent dashboard."""
    await _assert_parent_of(_parent, student_id)
    pack_id = _default_ready_pack_id()
    if pack_id is None:
        raise HTTPException(status_code=400, detail="No course is ready yet")
    pack = _registry.get(pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="default pack not loaded")
    assert pack is not None
    state = await compute_learner_state(student_id=student_id, pack=pack, store=_store)
    return state.model_dump(mode="json")


@app.post("/api/parent/children/link")
async def link_child(
    req: LinkChildRequest,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> dict[str, Any]:
    """Parent requests to link a child by email; the child must approve first."""
    from edututor_api.auth.service import request_child_link

    try:
        result = await request_child_link(parent, req.student_email.strip().lower())
        return {
            "linked": False,
            "pending": True,
            "request_id": result.id,
            "student_id": result.student_id,
            "message": (
                "Link request sent. The student must approve it before you can "
                "see their progress."
            ),
        }
    except (LookupError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/parent/{student_id}/courses")
async def update_parent_child_courses(
    student_id: str,
    req: UpdateChildCoursesRequest,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> dict[str, Any]:
    """Parent updates the courses (packs) attached to a linked child."""
    try:
        await update_child_courses(
            parent, student_id, list(req.selected_pack_ids)
        )
    except (LookupError, ValueError, PermissionError) as exc:
        status_code = 403 if isinstance(exc, PermissionError) else 404
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    # Return the refreshed course list.
    return await parent_courses(student_id, parent)


@app.get("/api/parent/{student_id}/report")
async def parent_session_report(
    student_id: str,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> list[SessionReport]:
    """Per-session score and timing report for a linked child.

    Parent-safe: categorical state and time spent only, no raw question text or
    student answers. Use this to see how long each question took and the outcome.
    """
    from edututor_api.auth.service import get_user_by_id

    user = await get_user_by_id(student_id)
    if user is None or user.role != "student":
        raise HTTPException(status_code=404, detail="student not found")
    await _assert_parent_of(parent, student_id)

    events = await _store.read_all(student_id=student_id)
    by_session: dict[str, list[AttemptEvent]] = {}
    for ev in events:
        by_session.setdefault(ev.session_id, []).append(ev)

    reports: list[SessionReport] = []
    for session_id, evs in sorted(by_session.items(), key=lambda kv: kv[1][0].timestamp):
        evs = sorted(evs, key=lambda e: e.timestamp)
        started_at = evs[0].timestamp
        ended_at = evs[-1].timestamp
        total_time_seconds = max(0, int((ended_at - started_at).total_seconds()))
        attempts = [
            SessionAttempt(
                concept_id=ev.concept_id,
                hurdle=ev.hurdle.value,
                display_state=project_concept(ev.concept_id, events).display_state.value,
                time_spent_seconds=ev.time_spent_seconds,
                timestamp=ev.timestamp.isoformat(),
                band=(GradeBand(ev.band).code if 0 <= ev.band <= 3 else None),
            )
            for ev in evs
        ]
        reports.append(
            SessionReport(
                session_id=session_id,
                started_at=started_at.isoformat(),
                ended_at=ended_at.isoformat(),
                total_time_seconds=total_time_seconds,
                attempts=attempts,
            )
        )
    return reports


@app.get("/api/parent/children")
async def list_linked_children(
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> ChildrenResponse:
    """List all children linked to the authenticated parent."""
    rows = await list_linked_children_for_parent(parent)
    children = [
        {
            "id": row.id,
            "linked_user_id": row.linked_user_id,
            "email": row.email,
            "role": "student",
            "display_name": row.name,
        }
        for row in rows
    ]
    return ChildrenResponse(children=children)


@app.delete("/api/parent/children/{child_id}")
async def delete_linked_child(
    child_id: str,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> dict[str, Any]:
    """Unlink a child profile from the authenticated parent."""
    try:
        await unlink_child(parent, child_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "unlinked", "linked": False, "child_id": child_id}


@app.get("/api/parent/{student_id}/courses")
async def parent_courses(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> dict[str, Any]:
    """Read-only list of a linked student's selected courses, for the parent overview."""

    from edututor_api.auth.service import get_student_profile, get_user_by_id

    user = await get_user_by_id(student_id)
    if user is None or user.role != "student":
        raise HTTPException(status_code=404, detail="student not found")
    await _assert_parent_of(_parent, student_id)
    profile = await get_student_profile(user)
    selected_pack_ids = profile.get("selected_pack_ids", [])
    course_rows = []
    for pack_id in selected_pack_ids:
        pack = _registry.get(pack_id)
        if pack is None:
            continue
        course_rows.append(
            {
                "pack_id": pack_id,
                "subject": _subject_label(pack.subject),
                "system": _system_label(pack.credential_schema),
                "level": pack.level,
                "title": pack.title,
            }
        )
    return {"courses": course_rows}


@app.get("/api/parent/{student_id}")
async def parent_rollup(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> dict[str, Any]:
    """Parent dashboard data — categorical states only, no raw scores, no per-turn
    detail (CLAUDE.md invariants). Only parents can reach this route.
    """
    await _assert_parent_of(_parent, student_id)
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
    # Compute learner-state projection to enrich parent dashboard.
    default_pack_id = _default_ready_pack_id()
    pack = _registry.get(default_pack_id) if default_pack_id else None
    if pack is None:
        # Fallback: use the first loaded pack so parent view still works in dev.
        pack = next(iter(_registry.all()), None)
        if pack is None:
            raise HTTPException(status_code=404, detail="no packs loaded")
    learner_state = await compute_learner_state(
        student_id=student_id,
        pack=pack,
        store=_store,
    )
    return {
        "student_id": student_id,
        "summary": counts,
        "total_sessions": total_sessions,
        "concepts": cards,
        "time_spent_minutes": learner_state.time_spent_minutes,
        "next_focus": learner_state.next_focus,
    }


@app.get("/api/parent/{student_id}/rollup")
async def parent_weekly_rollup(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> dict[str, Any]:
    """Phase-2 weekly rollup: multi-concept, clustered, with trajectory. The model is
    score-free by construction (see models/domain/rollup.py). Parents only."""
    await _assert_parent_of(_parent, student_id)
    events = await _store.read_all(student_id=student_id)
    # Use the default ready pack's concept clusters for the rollup mapping.
    default_pack_id = _default_ready_pack_id()
    default_pack = _registry.get(default_pack_id) if default_pack_id else None
    clusters = default_pack.concept_clusters() if default_pack else {}
    rollup = build_weekly_rollup(student_id, events, concept_clusters=clusters)
    return {"headline": rollup.headline(), **rollup.model_dump(mode="json")}


@app.get("/api/parent/{student_id}/digest", response_class=PlainTextResponse)
async def parent_digest_text(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> str:
    """Preview the Saturday digest (plain text) for this student. Parents only."""
    await _assert_parent_of(_parent, student_id)
    events = await _store.read_all(student_id=student_id)
    default_pack_id = _default_ready_pack_id()
    default_pack = _registry.get(default_pack_id) if default_pack_id else None
    clusters = default_pack.concept_clusters() if default_pack else {}
    rollup = build_weekly_rollup(student_id, events, concept_clusters=clusters)
    return render_text(rollup)


@app.get("/api/parent/{student_id}/digest.html", response_class=HTMLResponse)
async def parent_digest_html(
    student_id: str,
    _parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> str:
    """Preview the Saturday digest (HTML email body) for this student. Parents only."""
    await _assert_parent_of(_parent, student_id)
    events = await _store.read_all(student_id=student_id)
    default_pack = _registry.get(DEFAULT_PACK_ID)
    clusters = default_pack.concept_clusters() if default_pack else {}
    rollup = build_weekly_rollup(student_id, events, concept_clusters=clusters)
    return render_html(rollup)