"""Mastery domain models (Pydantic v2).

Event-sourced: attempts are append-only facts. Mastery is a *projection* computed
from events, never stored as source-of-truth (CLAUDE.md invariant). The three-hurdle
model (Solve 0.3 / Explain 0.4 / Transfer 0.3) and the "Owned" gate live here as the
domain's core vocabulary.

Bands are now ordinal ints (data-driven credential schemas). For NCEA the ordinals
0..3 map to N/A/M/E and BAND_SCORE gives the competence value for each. Packs using
non-NCEA schemas must supply their own band-score map; the default NCEA map is kept
here for backward compatibility with the heuristic grader and tests.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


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

# Default NCEA band -> competence score. Bands are now ordinal ints.
# For NCEA: 0=N (0.0), 1=A (0.55), 2=M (0.8), 3=E (1.0).
# Other schemas normalise linearly by ordinal (see mastery_engine).
DEFAULT_BAND_SCORE: dict[int, float] = {
    0: 0.0,
    1: 0.55,
    2: 0.8,
    3: 1.0,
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
    graded. This is the unit of the event store.

    ``band`` is the ordinal int within the pack's credential schema (0 = lowest).
    ``schema_name`` records which credential schema the ordinal belongs to, so a
    multi-curriculum store can be interpreted correctly."""

    event_type: str = "attempt"
    student_id: str
    concept_id: str
    hurdle: Hurdle
    band: int
    schema_name: str = "ncea_v2024"
    surface: Surface = Surface.CHAT
    session_id: str
    timestamp: datetime
    provider_name: str = "unknown"
    model_name: str = "unknown"
    # Time spent on this specific attempt, in seconds, measured from the moment the
    # question was presented until the answer was submitted. Optional for events
    # created by older code or bulk imports.
    time_spent_seconds: int | None = None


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
