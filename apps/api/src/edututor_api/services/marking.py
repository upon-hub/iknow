"""Marking pipeline — the existential-risk spike.

Two LLM calls, deliberately separated (BUILD_ROADMAP Phase 1 risk mitigation:
"exemplar-anchored prompting + rubric extraction as a separate LLM call"):

  1. extract_rubric_evidence  — per-criterion evidence read (classification-ish, Haiku).
  2. assign_grade_band        — exemplar-anchored band assignment (reasoning, Sonnet).

This module is business logic: it depends on the ``LLMClient`` Protocol only, never
on a provider SDK.
"""

from __future__ import annotations

import json

from edututor_api.llm.client import LLMClient
from edututor_api.models.domain.marking import (
    CriterionEvidence,
    CriterionStatus,
    Exemplar,
    GradeBand,
    MarkingResult,
    RubricCriterion,
    RubricExtraction,
)

_EXTRACT_SYSTEM = (
    "You are a meticulous NCEA marker's assistant. You do not assign a grade. You only "
    "report, criterion by criterion, what evidence the student's answer contains, strictly "
    "against the marking schedule. Be conservative: if the answer does not clearly show "
    "something, mark it not_met. Output JSON only."
)

_GRADE_SYSTEM = (
    "You are an experienced NCEA examiner. Assign exactly one holistic grade band "
    "(N, A, M, or E) using the official band descriptors and the worked exemplars as "
    "calibration anchors. The exemplars define the standard; judge the student against them, "
    "not against your own expectations. Output JSON only."
)


def _criteria_block(criteria: list[RubricCriterion]) -> str:
    lines = []
    for c in criteria:
        lines.append(
            f"- id={c.id} (concept: {c.concept})\n"
            f"    requirement: {c.description}\n"
            f"    Achieved: {c.achieved}\n    Merit: {c.merit}\n    Excellence: {c.excellence}"
        )
    return "\n".join(lines)


def _exemplar_block(exemplars: list[Exemplar]) -> str:
    ordered = sorted(exemplars, key=lambda e: e.band)
    return "\n\n".join(
        f"[{e.band.code} — {e.band.name}] Q: {e.question}\nExemplar answer: {e.answer}"
        for e in ordered
    )


async def extract_rubric_evidence(
    *,
    question: str,
    student_answer: str,
    criteria: list[RubricCriterion],
    llm: LLMClient,
    model: str,
) -> RubricExtraction:
    prompt = (
        f"QUESTION:\n{question}\n\n"
        f"STUDENT ANSWER:\n{student_answer}\n\n"
        f"MARKING SCHEDULE CRITERIA:\n{_criteria_block(criteria)}\n\n"
        'Return JSON: {"evidence": [{"criterion_id": str, '
        '"status": "not_met"|"partial"|"met", "justification": str}]}. '
        "Include every criterion_id exactly once."
    )
    raw = await llm.complete_json(system=_EXTRACT_SYSTEM, prompt=prompt, model=model)
    status_map = {"not_met": 0, "partial": 1, "met": 2}
    evidence = [
        CriterionEvidence(
            criterion_id=str(e["criterion_id"]),
            status=CriterionStatus(status_map[str(e["status"]).lower()]),
            justification=str(e.get("justification", "")),
        )
        for e in raw.get("evidence", [])
    ]
    return RubricExtraction(evidence=evidence)


async def assign_grade_band(
    *,
    question: str,
    extraction: RubricExtraction,
    band_descriptors: dict[str, str],
    exemplars: list[Exemplar],
    llm: LLMClient,
    model: str,
) -> MarkingResult:
    descriptors = "\n".join(f"{k}: {v}" for k, v in band_descriptors.items())
    evidence_json = json.dumps(
        [
            {
                "criterion_id": e.criterion_id,
                "status": e.status.name.lower(),
                "why": e.justification,
            }
            for e in extraction.evidence
        ],
        indent=2,
    )
    prompt = (
        f"QUESTION:\n{question}\n\n"
        f"BAND DESCRIPTORS:\n{descriptors}\n\n"
        f"CALIBRATION EXEMPLARS:\n{_exemplar_block(exemplars)}\n\n"
        f"EXTRACTED EVIDENCE FOR THIS ANSWER:\n{evidence_json}\n\n"
        'Return JSON: {"band": "N"|"A"|"M"|"E", "reasoning": str, '
        '"confidence": number between 0 and 1}.'
    )
    raw = await llm.complete_json(system=_GRADE_SYSTEM, prompt=prompt, model=model)
    return MarkingResult(
        band=GradeBand.from_str(str(raw["band"])),
        reasoning=str(raw.get("reasoning", "")),
        confidence=float(raw.get("confidence", 0.0)),
    )


async def mark_answer(
    *,
    question: str,
    student_answer: str,
    criteria: list[RubricCriterion],
    band_descriptors: dict[str, str],
    exemplars: list[Exemplar],
    llm: LLMClient,
    model_extract: str,
    model_grade: str,
) -> MarkingResult:
    """Full pipeline: extract evidence, then assign a band anchored on exemplars."""
    extraction = await extract_rubric_evidence(
        question=question,
        student_answer=student_answer,
        criteria=criteria,
        llm=llm,
        model=model_extract,
    )
    return await assign_grade_band(
        question=question,
        extraction=extraction,
        band_descriptors=band_descriptors,
        exemplars=exemplars,
        llm=llm,
        model=model_grade,
    )
