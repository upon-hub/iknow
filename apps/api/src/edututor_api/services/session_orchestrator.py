"""Session orchestrator — the daily-session state machine.

States (CLAUDE.md): open -> anchor -> standard_practice -> transfer_challenge -> close.
Each practice/transfer phase grades the student's answer (marking pipeline) and emits
an append-only AttemptEvent. The orchestrator owns *flow*; it does not own scoring
(marking pipeline) or mastery (mastery_engine) — those are separate services it calls.

Phase A is chat-only and synchronous; there is no NATS fan-out. Events go straight to
the event store, and mastery is re-projected on read.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from edututor_api.curriculum.pack import CurriculumPack
from edututor_api.llm.client import LLMClient
from edututor_api.models.domain.mastery import (
    AttemptEvent,
    ConceptMastery,
    Hurdle,
    Surface,
)
from edututor_api.services.marking import mark_answer
from edututor_api.services.mastery_engine import project_concept
from edututor_api.storage.event_store import JsonlEventStore


class Phase(StrEnum):
    OPEN = "open"
    ANCHOR = "anchor"
    STANDARD_PRACTICE = "standard_practice"
    TRANSFER_CHALLENGE = "transfer_challenge"
    CLOSE = "close"


# Which hurdle each grading phase exercises.
_PHASE_HURDLE: dict[Phase, Hurdle] = {
    Phase.ANCHOR: Hurdle.SOLVE,
    Phase.STANDARD_PRACTICE: Hurdle.EXPLAIN,
    Phase.TRANSFER_CHALLENGE: Hurdle.TRANSFER,
}

_PHASE_ORDER: list[Phase] = [
    Phase.OPEN,
    Phase.ANCHOR,
    Phase.STANDARD_PRACTICE,
    Phase.TRANSFER_CHALLENGE,
    Phase.CLOSE,
]


@dataclass
class TurnResult:
    phase: Phase
    band: int | None
    band_code: str | None
    reasoning: str
    next_phase: Phase


@dataclass
class ChatGradeResult:
    """Outcome of grading one chat-posed answer (no state-machine advance)."""

    band: int
    band_code: str
    reasoning: str


@dataclass
class Session:
    """In-memory session state. Graded turns are persisted as events; this object is
    just the cursor through the state machine for one sitting."""

    student_id: str
    concept_id: str
    pack: CurriculumPack
    llm: LLMClient
    store: JsonlEventStore
    model_extract: str
    model_grade: str
    provider_name: str = "unknown"
    model_name: str = "unknown"
    surface: Surface = Surface.CHAT
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    phase: Phase = Phase.OPEN
    question_shown_at: datetime | None = field(default=None, repr=False)
    # Chat-grading pending state: when the tutor poses a your-turn question in the
    # chat flow, record it so a later explicit "submit for grading" can be scored
    # against the right concept without relying on the anchor/standard/transfer
    # state machine (which chat does not drive).
    pending_question: str | None = field(default=None, repr=False)
    pending_concept: str | None = field(default=None, repr=False)

    def _advance(self) -> Phase:
        idx = _PHASE_ORDER.index(self.phase)
        self.phase = _PHASE_ORDER[min(idx + 1, len(_PHASE_ORDER) - 1)]
        return self.phase

    async def submit(self, question: str, student_answer: str) -> TurnResult:
        """Grade one answer for the current phase, persist the event, advance state."""
        current = self.phase
        hurdle = _PHASE_HURDLE.get(current)
        if hurdle is None:
            raise ValueError(f"Phase {current} does not accept graded answers")

        result = await mark_answer(
            question=question,
            student_answer=student_answer,
            criteria=self.pack.criteria_for(self.concept_id),
            band_descriptors=self.pack.band_descriptors,
            exemplars=self.pack.exemplars_for(self.concept_id),
            llm=self.llm,
            model_extract=self.model_extract,
            model_grade=self.model_grade,
            band_def=self.pack.band_definition,
            schema_name=self.pack.credential_schema,
        )

        now = datetime.now(UTC)
        time_spent_seconds: int | None = None
        if self.question_shown_at is not None:
            time_spent_seconds = max(0, int((now - self.question_shown_at).total_seconds()))

        await self.store.append(
            AttemptEvent(
                student_id=self.student_id,
                concept_id=self.concept_id,
                hurdle=hurdle,
                band=result.band,
                schema_name=self.pack.credential_schema,
                surface=self.surface,
                session_id=self.session_id,
                timestamp=now,
                provider_name=self.provider_name,
                model_name=self.model_name,
                time_spent_seconds=time_spent_seconds,
            )
        )
        self.question_shown_at = now
        return TurnResult(
            phase=current,
            band=result.band,
            band_code=self.pack.band_definition.code_of(result.band),
            reasoning=result.reasoning,
            next_phase=self._advance(),
        )

    async def submit_chat_answer(self, question: str, student_answer: str) -> ChatGradeResult:
        """Grade one answer posed inside the chat flow.

        Unlike :meth:`submit`, this does NOT drive the anchor/standard/transfer
        state machine (chat has no such phases). It always grades against the
        Explain hurdle — chat your-turn questions ask the student to show their
        reasoning step by step — and emits the same append-only ``AttemptEvent``
        the rest of the pipeline uses, so the parent report picks it up with no
        extra wiring. The event must be all-or-nothing: if ``mark_answer`` raises,
        nothing is appended.
        """
        result = await mark_answer(
            question=question,
            student_answer=student_answer,
            criteria=self.pack.criteria_for(self.concept_id),
            band_descriptors=self.pack.band_descriptors,
            exemplars=self.pack.exemplars_for(self.concept_id),
            llm=self.llm,
            model_extract=self.model_extract,
            model_grade=self.model_grade,
            band_def=self.pack.band_definition,
            schema_name=self.pack.credential_schema,
        )

        now = datetime.now(UTC)
        time_spent_seconds: int | None = None
        if self.question_shown_at is not None:
            time_spent_seconds = max(0, int((now - self.question_shown_at).total_seconds()))

        await self.store.append(
            AttemptEvent(
                student_id=self.student_id,
                concept_id=self.concept_id,
                hurdle=Hurdle.EXPLAIN,
                band=result.band,
                schema_name=self.pack.credential_schema,
                surface=self.surface,
                session_id=self.session_id,
                timestamp=now,
                provider_name=self.provider_name,
                model_name=self.model_name,
                time_spent_seconds=time_spent_seconds,
            )
        )
        self.question_shown_at = now
        return ChatGradeResult(
            band=result.band,
            band_code=self.pack.band_definition.code_of(result.band),
            reasoning=result.reasoning,
        )

    def open(self) -> Phase:
        self.phase = Phase.ANCHOR
        self.question_shown_at = datetime.now(UTC)
        return self.phase

    def close(self) -> Phase:
        self.phase = Phase.CLOSE
        return self.phase

    async def mastery(self) -> ConceptMastery:
        """Re-project mastery from the full event store — never from a cache."""
        events = await self.store.read_all(
            concept_id=self.concept_id, student_id=self.student_id
        )
        return project_concept(self.concept_id, events)
