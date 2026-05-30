"""Pipeline wiring — uses the StubLLMClient so it runs offline with no API key.

Verifies: two-call sequencing (extract -> grade), correct model routing, JSON
parsing robustness, and that a scripted 'examiner' flows through to the report.
"""

from __future__ import annotations

import asyncio
from typing import Any

from edututor_api.curriculum.pack import load_pack
from edututor_api.llm.client import StubLLMClient, parse_json_object
from edututor_api.models.domain.marking import GradeBand
from edututor_api.services.marking import mark_answer
from edututor_api.services.marking_eval import run_eval

EXTRACT_MODEL = "stub-extract"
GRADE_MODEL = "stub-grade"


def _extract_handler(_system: str, _prompt: str) -> dict[str, Any]:
    # Pretends every criterion is met; the pipeline only needs well-formed evidence.
    return {"evidence": [{"criterion_id": "any", "status": "met", "justification": "ok"}]}


def _grade_handler_returns(band_code: str):
    def handler(_system: str, _prompt: str) -> dict[str, Any]:
        # Return inside a markdown fence to also exercise the JSON extractor.
        return {"band": band_code, "reasoning": "scripted", "confidence": 0.9}

    return handler


def test_parse_json_object_handles_fences_and_prose() -> None:
    assert parse_json_object('Here you go:\n```json\n{"band": "M"}\n```') == {"band": "M"}
    assert parse_json_object('{"band": "E"} trailing junk') == {"band": "E"}


def test_mark_answer_routes_two_models_in_order() -> None:
    stub = StubLLMClient(
        {EXTRACT_MODEL: _extract_handler, GRADE_MODEL: _grade_handler_returns("M")}
    )
    result = asyncio.run(
        mark_answer(
            question="q",
            student_answer="a",
            criteria=[],
            band_descriptors={"M": "merit"},
            exemplars=[],
            llm=stub,
            model_extract=EXTRACT_MODEL,
            model_grade=GRADE_MODEL,
        )
    )
    assert result.band is GradeBand.MERIT
    assert [model for model, _, _ in stub.calls] == [EXTRACT_MODEL, GRADE_MODEL]


def test_run_eval_against_real_pack_with_perfect_stub() -> None:
    """Load the actual Wave pack and have the stub 'examiner' echo each gold item's
    expected band. End-to-end this must yield perfect agreement and flag placeholders."""
    pack = load_pack("ncea_l1_physics_waves")
    expected_by_question = {g.question: g.expected_band.code for g in pack.gold_set}

    def perfect_grader(_system: str, prompt: str) -> dict[str, Any]:
        for question, code in expected_by_question.items():
            if question[:40] in prompt:
                return {"band": code, "reasoning": "echo", "confidence": 1.0}
        raise AssertionError("grader prompt did not contain a known question")

    stub = StubLLMClient({EXTRACT_MODEL: _extract_handler, GRADE_MODEL: perfect_grader})
    report, graded = asyncio.run(
        run_eval("ncea_l1_physics_waves", llm=stub, model_extract=EXTRACT_MODEL, model_grade=GRADE_MODEL)
    )

    assert report.n == len(pack.gold_set)
    assert report.exact_agreement == 1.0
    assert report.quadratic_weighted_kappa == 1.0
    assert report.placeholder_warning is True  # gold set is placeholder data
    assert len(graded) == len(pack.gold_set)
