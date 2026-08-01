"""Evidence-coverage marking pipeline.

The LLM no longer assigns a holistic band. It only reports, per criterion, whether
the student's answer provides the required evidence (not_met | partial | met).
A deterministic mapper then derives the band or mark total.

This addresses the M/E collapse root cause: the LLM makes near-binary decisions
against explicit evidence statements, which are far easier to label and agree on
than holistic NCEA band language. The trust gate is therefore primarily a
per-criterion agreement metric; band exact and QWK are derived secondary outputs.
"""

from __future__ import annotations

from collections.abc import Sequence

from edututor_api.llm.client import LLMClient
from edututor_api.models.domain.marking import (
    CriterionEvidence,
    CriterionStatus,
    GradeBandDefinition,
    MarkingResult,
    RubricCriterion,
    RubricExtraction,
)


class EvidenceMarkingResult(MarkingResult):
    """Extended result that carries the per-criterion evidence read."""

    extraction: RubricExtraction
    criterion_hits: dict[str, CriterionStatus]


async def extract_rubric_evidence(
    *,
    question: str,
    student_answer: str,
    criteria: list[RubricCriterion],
    llm: LLMClient,
    model: str,
    schema_name: str = "ncea_v2024",
) -> RubricExtraction:
    """Single LLM call: per-criterion evidence only. No band assignment."""

    def _criteria_block(criteria: list[RubricCriterion]) -> str:
        lines = []
        for c in criteria:
            lines.append(
                f"- id={c.id}\n"
                f"    requirement: {c.description}\n"
                f"    achieved: {c.achieved}\n"
                f"    merit: {c.merit}\n"
                f"    excellence: {c.excellence}"
            )
        return "\n".join(lines)

    system = (
        f"You are a meticulous {schema_name} marker's assistant. You do NOT assign a grade. "
        "You only report, criterion by criterion, whether the student's answer contains the "
        "required evidence. Be conservative: if the answer does not clearly show something, "
        "mark it not_met. Output JSON only."
    )
    prompt = (
        f"QUESTION:\n{question}\n\n"
        f"STUDENT ANSWER:\n{student_answer}\n\n"
        f"MARKING SCHEDULE CRITERIA:\n{_criteria_block(criteria)}\n\n"
        'Return JSON: {"evidence": [{"criterion_id": str, '
        '"status": "not_met"|"partial"|"met", "justification": str}]}. '
        "Include every criterion_id exactly once."
    )
    raw = await llm.complete_json(system=system, prompt=prompt, model=model)
    status_map = {
        "not_met": CriterionStatus.NOT_MET,
        "partial": CriterionStatus.PARTIAL,
        "met": CriterionStatus.MET,
    }
    evidence = [
        CriterionEvidence(
            criterion_id=str(e["criterion_id"]),
            status=status_map[str(e["status"]).lower()],
            justification=str(e.get("justification", "")),
        )
        for e in raw.get("evidence", [])
    ]
    return RubricExtraction(evidence=evidence)


def _banded_band_from_evidence(
    criteria: Sequence[RubricCriterion],
    extraction: RubricExtraction,
    band_def: GradeBandDefinition,
) -> int:
    """Cumulative band gating from per-criterion evidence.

    - A criterion gates the band named by ``band_level``.
    - Achieved requires all A criteria met.
    - Merit requires all A and all M criteria met.
    - Excellence requires all criteria met.
    - Partial is never a promotion path; it counts as not_met for band gating.
    """
    status_by_id = {e.criterion_id: e.status for e in extraction.evidence}

    def _met(criterion: RubricCriterion) -> bool:
        return status_by_id.get(criterion.id, CriterionStatus.NOT_MET) == CriterionStatus.MET

    # Build cumulative gates. For NCEA, levels are A < M < E.
    level_order: list[str] = []
    seen: set[str] = set()
    for c in criteria:
        if c.band_level and c.band_level not in seen:
            level_order.append(c.band_level)
            seen.add(c.band_level)
    if not level_order:
        # No band levels declared: everything gates the lowest band.
        level_order = [band_def.codes()[0]]

    achieved_level = 0
    for level in level_order:
        level_criteria = [c for c in criteria if c.band_level == level]
        if level_criteria and all(_met(c) for c in level_criteria):
            achieved_level = band_def.from_str(level)
        else:
            break
    return achieved_level


def _marks_total_from_evidence(
    criteria: Sequence[RubricCriterion],
    extraction: RubricExtraction,
) -> int:
    """Sum awarded marks from met criteria. Partial awards zero marks."""
    status_by_id = {e.criterion_id: e.status for e in extraction.evidence}
    total = 0
    for c in criteria:
        marks = c.marks or 0
        if status_by_id.get(c.id, CriterionStatus.NOT_MET) == CriterionStatus.MET:
            total += marks
    return total


async def mark_by_evidence_coverage(
    *,
    question: str,
    student_answer: str,
    criteria: list[RubricCriterion],
    llm: LLMClient,
    model: str,
    band_def: GradeBandDefinition,
    scheme_type: str = "banded",
    schema_name: str = "ncea_v2024",
) -> EvidenceMarkingResult:
    """Evidence-only marking with deterministic derivation.

    For ``scheme_type == "banded"`` the returned ``band`` is the ordinal band reached.
    For ``scheme_type == "marks"`` the returned ``band`` is the raw mark total (treat
    as a score, not an ordinal band).
    """
    extraction = await extract_rubric_evidence(
        question=question,
        student_answer=student_answer,
        criteria=criteria,
        llm=llm,
        model=model,
        schema_name=schema_name,
    )

    if scheme_type == "marks":
        band = _marks_total_from_evidence(criteria, extraction)
    else:
        band = _banded_band_from_evidence(criteria, extraction, band_def)

    criterion_hits = {e.criterion_id: e.status for e in extraction.evidence}

    # Build a short reasoning string from the evidence.
    reasons = []
    for c in criteria:
        status = criterion_hits.get(c.id, CriterionStatus.NOT_MET)
        reasons.append(f"{c.id}: {status.name.lower()}")
    reasoning = "; ".join(reasons)

    return EvidenceMarkingResult(
        band=band,
        reasoning=reasoning,
        confidence=0.0,  # not used in evidence path; caller may override
        extraction=extraction,
        criterion_hits=criterion_hits,
    )
