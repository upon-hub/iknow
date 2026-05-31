"""Domain models for marking (Pydantic v2).

NCEA grading is an ordinal scale: Not Achieved < Achieved < Merit < Excellence.
The ordinal value matters — "adjacent" disagreements (e.g. M vs E) are far less
serious than "gross" ones (e.g. N vs E), and the reliability metrics weight by it.
"""

from __future__ import annotations

from enum import IntEnum

from pydantic import BaseModel, Field


class GradeBand(IntEnum):
    """NCEA grade bands as an ordinal scale."""

    NOT_ACHIEVED = 0
    ACHIEVED = 1
    MERIT = 2
    EXCELLENCE = 3

    @property
    def code(self) -> str:
        return {0: "N", 1: "A", 2: "M", 3: "E"}[self.value]

    @classmethod
    def from_str(cls, raw: str) -> GradeBand:
        """Parse a band from a model/gold-set string: accepts 'N'/'A'/'M'/'E' or
        full names, case-insensitive."""
        key = raw.strip().upper()
        by_code = {"N": cls.NOT_ACHIEVED, "A": cls.ACHIEVED, "M": cls.MERIT, "E": cls.EXCELLENCE}
        if key in by_code:
            return by_code[key]
        by_name = {b.name.replace("_", " "): b for b in cls}
        if key in by_name:
            return by_name[key]
        raise ValueError(f"Unrecognised grade band: {raw!r}")


class CriterionStatus(IntEnum):
    NOT_MET = 0
    PARTIAL = 1
    MET = 2


class RubricCriterion(BaseModel):
    """One markable criterion from the marking schedule."""

    id: str
    concept: str
    description: str
    achieved: str = Field(description="What an Achieved-level response shows for this criterion")
    merit: str = Field(description="What a Merit-level response shows")
    excellence: str = Field(description="What an Excellence-level response shows")


class CriterionEvidence(BaseModel):
    """The extractor's read on whether one criterion is evidenced in the answer."""

    criterion_id: str
    status: CriterionStatus
    justification: str


class RubricExtraction(BaseModel):
    """Output of the first pipeline call."""

    evidence: list[CriterionEvidence]


class MarkingResult(BaseModel):
    """Output of the second pipeline call — the assigned band."""

    band: GradeBand
    reasoning: str
    confidence: float = Field(ge=0.0, le=1.0)


class Exemplar(BaseModel):
    """An anchor answer at a known band, used to calibrate the grader."""

    id: str
    concept: str
    band: GradeBand
    question: str
    answer: str


class GoldItem(BaseModel):
    """A human-graded answer used to measure the pipeline's reliability."""

    id: str
    concept: str
    question: str
    student_answer: str
    expected_band: GradeBand
    source: str = Field(
        description="'verified' (authoritative) or 'placeholder' (needs NZQA check)"
    )
    notes: str = ""


class GradedItem(BaseModel):
    """A gold item paired with the pipeline's prediction."""

    item: GoldItem
    predicted: MarkingResult


class EvalReport(BaseModel):
    """Aggregate reliability metrics over a gold set."""

    n: int
    exact_agreement: float
    adjacent_agreement: float
    quadratic_weighted_kappa: float
    confusion: dict[str, dict[str, int]]
    per_band_recall: dict[str, float]
    placeholder_warning: bool = Field(
        description="True if any gold item is unverified placeholder data — metrics are "
        "mechanism-only until real NZQA gradings replace them"
    )

    def passes(self, *, min_exact: float = 0.85, min_kappa: float = 0.80) -> bool:
        """Trust gate. Defaults are deliberately strict (see assessment doc §4):
        80% alignment is a trust-killer for a high-stakes academic product."""
        return self.exact_agreement >= min_exact and self.quadratic_weighted_kappa >= min_kappa
