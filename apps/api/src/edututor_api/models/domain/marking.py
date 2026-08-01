"""Domain models for marking (Pydantic v2).

Grading is an ordinal scale whose bands are defined per credential schema
(NCEA: Not Achieved < Achieved < Merit < Excellence; Cambridge: E < D < C < B < A < A*;
IB: 1 < 2 < ... < 7). The ordinal value matters — "adjacent" disagreements
(e.g. M vs E) are far less serious than "gross" ones (e.g. N vs E), and the
reliability metrics weight by it.

``GradeBand`` is retained as an IntEnum for NCEA backward-compatibility (tests,
heuristic grader, BAND_SCORE mapping). ``GradeBandDefinition`` is the
data-driven generalisation: it maps band codes/names to ordinals and is loaded
from ``pack.yaml`` via the ``credential_schema`` field.
"""

from __future__ import annotations

from collections.abc import Iterator
from enum import IntEnum

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Legacy NCEA IntEnum — kept for backward compatibility with the heuristic
# grader, mastery BAND_SCORE, and existing tests.  New code should use
# GradeBandDefinition / CREDENTIAL_SCHEMAS instead.
# ---------------------------------------------------------------------------
class GradeBand(IntEnum):
    """NCEA grade bands as an ordinal scale (legacy)."""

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


# ---------------------------------------------------------------------------
# Data-driven band definitions
# ---------------------------------------------------------------------------
class BandEntry(BaseModel):
    """One band on the ordinal scale."""

    code: str = Field(description="Short code, e.g. 'N', 'A*', '7'")
    name: str = Field(description="Human-readable name, e.g. 'Not Achieved'")
    ordinal: int = Field(ge=0, description="Position on the ordinal scale (0 = lowest)")


class GradeBandDefinition(BaseModel):
    """A complete ordinal band definition for one credential schema.

    Loaded from ``pack.yaml`` (or the ``CREDENTIAL_SCHEMAS`` registry) and used
    throughout the marking pipeline so that the same code works for NCEA,
    Cambridge A-Level, and IB.
    """

    schema_name: str
    bands: list[BandEntry]

    @property
    def num_bands(self) -> int:
        return len(self.bands)

    @property
    def max_ordinal(self) -> int:
        return len(self.bands) - 1

    def code_of(self, ordinal: int) -> str:
        for b in self.bands:
            if b.ordinal == ordinal:
                return b.code
        raise ValueError(f"No band with ordinal {ordinal} in schema {self.schema_name!r}")

    def name_of(self, ordinal: int) -> str:
        for b in self.bands:
            if b.ordinal == ordinal:
                return b.name
        raise ValueError(f"No band with ordinal {ordinal} in schema {self.schema_name!r}")

    def from_str(self, raw: str) -> int:
        """Parse a band code or name to its ordinal value.  Case-insensitive."""
        key = raw.strip().upper()
        for b in self.bands:
            names = {b.code.upper(), b.name.upper(), b.name.replace("_", " ").upper()}
            if key in names:
                return b.ordinal
        raise ValueError(
            f"unknown band {raw!r}; expected one of: {[b.code for b in self.bands]}"
        )

    def codes(self) -> list[str]:
        """All band codes, ordered by ordinal."""
        return [b.code for b in sorted(self.bands, key=lambda x: x.ordinal)]

    def names(self) -> list[str]:
        return [b.name for b in sorted(self.bands, key=lambda x: x.ordinal)]

    def ordinals(self) -> list[int]:
        return list(range(len(self.bands)))

    def __iter__(self) -> Iterator[int]:  # type: ignore[override]
        return iter(self.ordinals())

    def __len__(self) -> int:
        return len(self.bands)


# ---------------------------------------------------------------------------
# Built-in credential schemas — referenced by pack.yaml's credential_schema
# field.  Packs can also define custom bands inline (loaded by load_pack).
# ---------------------------------------------------------------------------
CREDENTIAL_SCHEMAS: dict[str, GradeBandDefinition] = {
    "ncea_v2024": GradeBandDefinition(
        schema_name="ncea_v2024",
        bands=[
            BandEntry(code="N", name="NOT_ACHIEVED", ordinal=0),
            BandEntry(code="A", name="ACHIEVED", ordinal=1),
            BandEntry(code="M", name="MERIT", ordinal=2),
            BandEntry(code="E", name="EXCELLENCE", ordinal=3),
        ],
    ),
    "cambridge_v2024": GradeBandDefinition(
        schema_name="cambridge_v2024",
        bands=[
            BandEntry(code="E", name="GRADE_E", ordinal=0),
            BandEntry(code="D", name="GRADE_D", ordinal=1),
            BandEntry(code="C", name="GRADE_C", ordinal=2),
            BandEntry(code="B", name="GRADE_B", ordinal=3),
            BandEntry(code="A", name="GRADE_A", ordinal=4),
            BandEntry(code="A*", name="GRADE_A_STAR", ordinal=5),
        ],
    ),
    "ib_v2024": GradeBandDefinition(
        schema_name="ib_v2024",
        bands=[
            BandEntry(code="1", name="GRADE_1", ordinal=0),
            BandEntry(code="2", name="GRADE_2", ordinal=1),
            BandEntry(code="3", name="GRADE_3", ordinal=2),
            BandEntry(code="4", name="GRADE_4", ordinal=3),
            BandEntry(code="5", name="GRADE_5", ordinal=4),
            BandEntry(code="6", name="GRADE_6", ordinal=5),
            BandEntry(code="7", name="GRADE_7", ordinal=6),
        ],
    ),
}


# ---------------------------------------------------------------------------
# Marking domain models (band fields are now ordinal ints)
# ---------------------------------------------------------------------------
class CriterionStatus(IntEnum):
    NOT_MET = 0
    PARTIAL = 1
    MET = 2


class RubricCriterion(BaseModel):
    """One markable criterion from the marking schedule."""

    id: str
    concept: str
    description: str = Field(description="What an Achieved-level response shows for this criterion")
    achieved: str = Field(description="What an Achieved-level response shows for this criterion")
    merit: str = Field(description="What a Merit-level response shows")
    excellence: str = Field(description="What an Excellence-level response shows")
    band_level: str | None = None  # e.g. 'A' | 'M' | 'E' for NCEA band gating
    marks: int | None = None  # raw marks for mark-based schemes
    standard_code: str | None = None  # syllabus section/objective reference
    source_ref: str | None = None  # authoritative source document + version


class CriterionEvidence(BaseModel):
    """The extractor's read on whether one criterion is evidenced in the answer."""

    criterion_id: str
    status: CriterionStatus
    justification: str


class RubricExtraction(BaseModel):
    """Output of the first pipeline call."""

    evidence: list[CriterionEvidence]


class MarkingResult(BaseModel):
    """Output of the second pipeline call — the assigned band (ordinal int)."""

    band: int
    reasoning: str
    confidence: float = Field(ge=0.0, le=1.0)


class Exemplar(BaseModel):
    """An anchor answer at a known band, used to calibrate the grader."""

    id: str
    concept: str
    band: int  # ordinal within the pack's credential schema
    question: str
    answer: str


class GoldItem(BaseModel):
    """A human-graded answer used to measure the pipeline's reliability."""

    id: str
    concept: str
    question: str
    student_answer: str
    expected_band: int  # ordinal within the pack's credential schema
    source: str = Field(
        description="'verified' (authoritative) or 'placeholder' (needs official check)"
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
        "mechanism-only until real gradings replace them"
    )

    def passes(self, *, min_exact: float = 0.85, min_kappa: float = 0.80) -> bool:
        """Trust gate. Defaults are deliberately strict (see assessment doc §4):
        80% alignment is a trust-killer for a high-stakes academic product."""
        return self.exact_agreement >= min_exact and self.quadratic_weighted_kappa >= min_kappa
