"""Mastery domain models (Pydantic v2).

Event-sourced: attempts are append-only facts. Mastery is a *projection* computed
from events, never stored as source-of-truth (CLAUDE.md invariant). The three-hurdle
model (Solve 0.3 / Explain 0.4 / Transfer 0.3) and the "Owned" gate live here as the
domain's core vocabulary.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from edututor_api.models.domain.marking import GradeBand


class Hurdle(StrEnum):
    SOLVE = "solve"
    EXPLAIN = "explain"
    TRANSFER = "transfer"


# Weighting of each hurdle toward the mastery score. Locked by CLAUDE.md.
HURDLE_WEIGHTS: dict[Hurdle, float] = {
    Hurdle.SOLVE: 0.3,
    Hurdle.EXPLAIN: 0.4,
    Hurdle.TRANSFER: 0.3,
}

# A grade band on a hurdle maps to a [0,1] competence score for that hurdle.
BAND_SCORE: dict[GradeBand, float] = {
    GradeBand.NOT_ACHIEVED: 0.0,
    GradeBand.ACHIEVED: 0.55,
    GradeBand.MERIT: 0.8,
    GradeBand.EXCELLENCE: 1.0,
}

DECAY_HALF_LIFE_DAYS = 14.0


class Surface(StrEnum):
    """Interaction surface an attempt came through. Phase A is chat-only, but the
    'Owned' gate requires >=2 distinct surfaces, so the field exists from day one.
    'retest' is the spaced-retest surface used by the gate."""

    CHAT = "chat"
    RETEST = "retest"
    QUIZ = "quiz"


class AttemptEvent(BaseModel):
    """An append-only fact: a student attempted one hurdle of one concept and was
    graded. This is the unit of the event store."""

    event_type: str = "attempt"
    student_id: str
    concept_id: str
    hurdle: Hurdle
    band: GradeBand
    surface: Surface = Surface.CHAT
    session_id: str
    timestamp: datetime


class DisplayState(StrEnum):
    """Parent-facing categorical state. The raw mastery score is NEVER exposed
    (CLAUDE.md invariant); only these states are."""

    OWNED = "Owned"
    CONSOLIDATING = "Consolidating"
    AT_RISK = "At Risk"
    UNTOUCHED = "Untouched"


class ConceptMastery(BaseModel):
    """Projection for one concept. `score` is internal-only; `display_state` is the
    only field safe to surface to a parent."""

    concept_id: str
    score: float = Field(ge=0.0, le=1.0)
    display_state: DisplayState
    attempts: int
    distinct_surfaces: int
    days_since_first_seen: float | None
    passed_spaced_retest: bool
    owned: bool
    hurdle_scores: dict[Hurdle, float]
