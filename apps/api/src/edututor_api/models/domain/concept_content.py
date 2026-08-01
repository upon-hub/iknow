"""Per-concept micro-lesson content loaded from pack YAML.

This is the curriculum-side payload that powers the hint ladder, worked examples,
and source citations for Phase A3/A5.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ConceptContent(BaseModel):
    """Structured micro-lesson material for one concept.

    Loaded from the optional ``concepts`` section of a pack's ``questions.yaml``.
    If a pack omits this section, the tutor falls back to the phase questions and
    its own scaffolding.
    """

    concept_id: str
    explanation: str = ""  # one-line core idea first
    worked_example: str = ""
    your_turn_question: str = ""
    verification_question: str = ""
    hint_ladder: list[str] = Field(default_factory=list)  # 4 rungs, escalating
    source_ref: str | None = None  # e.g. "Year 11 physics notes, section 4"
    standard_code: str | None = None  # syllabus section/objective reference
    verified_by: str | None = None  # human reviewer name/ID; null until signed off
    verified_at: str | None = None  # ISO timestamp; null until signed off
