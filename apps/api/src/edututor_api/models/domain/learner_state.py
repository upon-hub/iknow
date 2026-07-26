"""Learner state projection used by chat memory and parent dashboards.

Like mastery, this is a read-model computed from the event store plus the pack's
concept list. It is never persisted as source-of-truth.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel

from edututor_api.models.domain.mastery import AttemptEvent, DisplayState

if TYPE_CHECKING:
    from edututor_api.curriculum.pack import CurriculumPack
    from edututor_api.storage.event_store import JsonlEventStore


class LearnerState(BaseModel):
    """Parent-safe, student-facing snapshot of where the learner stands in a pack."""

    student_id: str
    pack_id: str
    concept_states: dict[str, str]  # concept_id -> DisplayState value
    weak_concepts: list[str]  # At Risk or Untouched, ordered by urgency
    consolidating_concepts: list[str]
    review_queue: list[str]  # weak + due-for-retest concepts
    untouched_concepts: list[str]
    last_session_at: str | None  # ISO timestamp
    last_concept_id: str | None
    next_focus: str | None
    total_attempts: int
    total_sessions: int
    time_spent_minutes: int


async def compute_learner_state(
    student_id: str,
    pack: CurriculumPack,
    store: JsonlEventStore,
) -> LearnerState:
    """Project learner state for one student + one pack."""
    from edututor_api.services.mastery_engine import project_concept

    events = sorted(
        [e for e in await store.read_all(student_id=student_id) if e.concept_id in pack.concepts],
        key=lambda e: e.timestamp,
    )

    concept_states: dict[str, str] = {}
    weak: list[str] = []
    consolidating: list[str] = []
    untouched: list[str] = []
    review_queue: list[str] = []

    for concept_id in pack.concepts:
        state = project_concept(concept_id, events).display_state
        concept_states[concept_id] = state.value
        if state == DisplayState.AT_RISK:
            weak.append(concept_id)
            review_queue.append(concept_id)
        elif state == DisplayState.UNTOUCHED:
            untouched.append(concept_id)
            weak.append(concept_id)
            review_queue.append(concept_id)
        elif state == DisplayState.CONSOLIDATING:
            consolidating.append(concept_id)
            review_queue.append(concept_id)

    last_session_at: datetime | None = None
    last_concept_id: str | None = None
    if events:
        last_event = events[-1]
        last_session_at = last_event.timestamp
        last_concept_id = last_event.concept_id

    session_ids = {e.session_id for e in events}
    total_attempts = len(events)
    total_sessions = len(session_ids)

    # Time spent: sum of per-session durations (first -> last event), capped at 90 min.
    by_session: dict[str, list[AttemptEvent]] = {}
    for e in events:
        by_session.setdefault(e.session_id, []).append(e)
    time_spent_minutes = 0
    for session_events in by_session.values():
        if not session_events:
            continue
        start = min(e.timestamp for e in session_events)
        end = max(e.timestamp for e in session_events)
        minutes = (end - start).total_seconds() / 60.0
        time_spent_minutes += min(int(minutes), 90)

    next_focus: str | None = None
    if review_queue:
        next_focus = review_queue[0]
    elif untouched:
        next_focus = untouched[0]
    elif pack.concepts:
        next_focus = pack.concepts[0]

    return LearnerState(
        student_id=student_id,
        pack_id=pack.pack_id,
        concept_states=concept_states,
        weak_concepts=weak,
        consolidating_concepts=consolidating,
        review_queue=review_queue,
        untouched_concepts=untouched,
        last_session_at=last_session_at.isoformat() if last_session_at else None,
        last_concept_id=last_concept_id,
        next_focus=next_focus,
        total_attempts=total_attempts,
        total_sessions=total_sessions,
        time_spent_minutes=time_spent_minutes,
    )
