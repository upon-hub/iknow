"""Marking pipeline — the existential-risk spike.

Two LLM calls, deliberately separated (BUILD_ROADMAP Phase 1 risk mitigation:
"exemplar-anchored prompting + rubric extraction as a separate LLM call"):

  1. extract_rubric_evidence  — per-criterion evidence read (classification-ish, Haiku).
  2. assign_grade_band        — exemplar-anchored band assignment (reasoning, Sonnet).

This module is business logic: it depends on the ``LLMClient`` Protocol only, never
on a provider SDK. Marking prompts are parameterised by the credential schema name
(NCEA, Cambridge A-Level, IB) and the band definition, so the same pipeline works
for any curriculum pack.
"""

from __future__ import annotations

import json

from edututor_api.llm.client import LLMClient
from edututor_api.models.domain.marking import (
    CriterionEvidence,
    CriterionStatus,
    Exemplar,
    GradeBandDefinition,
    MarkingResult,
    RubricCriterion,
    RubricExtraction,
)


def _extract_system(schema_name: str) -> str:
    return (
        f"You are a meticulous {schema_name} marker's assistant. You do not assign a grade. "
        "You only report, criterion by criterion, what evidence the student's answer contains, "
        "strictly against the marking schedule. Be conservative: if the answer does not clearly "
        "show something, mark it not_met. Output JSON only."
    )


def _grade_system(schema_name: str, band_def: GradeBandDefinition) -> str:
    codes = band_def.codes()
    codes_str = ", ".join(codes)
    return (
        f"You are an experienced {schema_name} examiner. Assign exactly one holistic grade band "
        f"({codes_str}) using the official band descriptors and the worked exemplars as "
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


def _exemplar_block(exemplars: list[Exemplar], band_def: GradeBandDefinition) -> str:
    ordered = sorted(exemplars, key=lambda e: e.band)
    return "\n\n".join(
        f"[{band_def.code_of(e.band)} — {band_def.name_of(e.band)}] Q: {e.question}\n"
        f"Exemplar answer: {e.answer}"
        for e in ordered
    )


async def extract_rubric_evidence(
    *,
    question: str,
    student_answer: str,
    criteria: list[RubricCriterion],
    llm: LLMClient,
    model: str,
    schema_name: str = "ncea_v2024",
) -> RubricExtraction:
    prompt = (
        f"QUESTION:\n{question}\n\n"
        f"STUDENT ANSWER:\n{student_answer}\n\n"
        f"MARKING SCHEDULE CRITERIA:\n{_criteria_block(criteria)}\n\n"
        'Return JSON: {"evidence": [{"criterion_id": str, '
        '"status": "not_met"|"partial"|"met", "justification": str}]}. '
        "Include every criterion_id exactly once."
    )
    raw = await llm.complete_json(system=_extract_system(schema_name), prompt=prompt, model=model)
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
    band_def: GradeBandDefinition,
    schema_name: str = "ncea_v2024",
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
    codes = band_def.codes()
    codes_quoted = " | ".join(f'"{c}"' for c in codes)
    prompt = (
        f"QUESTION:\n{question}\n\n"
        f"BAND DESCRIPTORS:\n{descriptors}\n\n"
        f"CALIBRATION EXEMPLARS:\n{_exemplar_block(exemplars, band_def)}\n\n"
        f"EXTRACTED EVIDENCE FOR THIS ANSWER:\n{evidence_json}\n\n"
        f'Return JSON: {{"band": {codes_quoted}, "reasoning": str, '
        '"confidence": number between 0 and 1}.'
    )
    raw = await llm.complete_json(
        system=_grade_system(schema_name, band_def),
        prompt=prompt,
        model=model,
    )
    return MarkingResult(
        band=band_def.from_str(str(raw["band"])),
        reasoning=raw.get("reasoning", ""),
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
    band_def: GradeBandDefinition,
    schema_name: str = "ncea_v2024",
) -> MarkingResult:
    """Full pipeline: extract evidence, then assign a band anchored on exemplars."""
    extraction = await extract_rubric_evidence(
        question=question,
        student_answer=student_answer,
        criteria=criteria,
        llm=llm,
        model=model_extract,
        schema_name=schema_name,
    )
    return await assign_grade_band(
        question=question,
        extraction=extraction,
        band_descriptors=band_descriptors,
        exemplars=exemplars,
        llm=llm,
        model=model_grade,
        band_def=band_def,
        schema_name=schema_name,
    )
