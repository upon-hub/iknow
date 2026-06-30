"""Pipeline wiring — uses the StubLLMClient so it runs offline with no API key.

Verifies: two-call sequencing (extract -> grade), correct model routing, JSON
parsing robustness, and that information flows from the extract call through to the
grade call (the extract call sees the raw answer) and stamps the expected band into
the evidence justification; the grade stub reads that band back out of the prompt
(the grade call sees the evidence). End-to-end this proves the extract->grade data
path carries information, yields perfect agreement, and flags placeholder data.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from edututor_api.curriculum.pack import load_pack
from edututor_api.llm.client import StubLLMClient, parse_json_object
from edututor_api.models.domain.marking import CREDENTIAL_SCHEMAS
from edututor_api.services.marking import mark_answer
from edututor_api.services.marking_eval import run_eval

EXTRACT_MODEL = "stub-extract"
GRADE_MODEL = "stub-grade"

# NCEA ordinals.
N, A, M, E = 0, 1, 2, 3
NCEA = CREDENTIAL_SCHEMAS["ncea_v2024"]


def _extract_handler(_system: str, _prompt: str) -> dict[str, Any]:
    # Pretends every criterion is met; the pipeline only needs well-formed evidence.
    return {"evidence": [{"criterion_id": "any", "status": "met", "justification": "ok"}]}


def _grade_handler_returns(band_code: str) -> Any:
    def handler(_system: str, _prompt: str) -> dict[str, Any]:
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
            band_def=NCEA,
            schema_name="ncea_v2024",
        )
    )
    assert result.band == M  # "M" -> ordinal 2
    assert [model for model, _, _ in stub.calls] == [EXTRACT_MODEL, GRADE_MODEL]


def test_run_eval_against_real_pack_flows_evidence_to_grade() -> None:
    """Load the actual Wave pack. The extract stub identifies each gold item by its
    answer (the extract call sees the raw answer) and stamps the expected band into
    the evidence justification; the grade stub reads that band back out of the prompt
    (the grade call sees the evidence). End-to-end this proves the extract->grade data
    path carries information, yields perfect agreement, and flags placeholder data."""
    pack = load_pack("ncea_l1_physics_waves")
    band_by_answer = {
        g.student_answer: pack.band_definition.code_of(g.expected_band)
        for g in pack.gold_set
    }
    assert len(band_by_answer) == len(pack.gold_set), "gold answers must be unique for this test"

    def extract_handler(_system: str, prompt: str) -> dict[str, Any]:
        for answer, code in band_by_answer.items():
            if answer[:50] in prompt:
                return {
                    "evidence": [
                        {"criterion_id": "x", "status": "met", "justification": f"BAND={code}"}
                    ]
                }
        raise AssertionError("extract prompt did not contain a known student answer")

    def grade_handler(_system: str, prompt: str) -> dict[str, Any]:
        match = re.search(r"BAND=([NAME])", prompt)
        assert match, "grade prompt did not carry evidence from the extract step"
        return {"band": match.group(1), "reasoning": "from-evidence", "confidence": 1.0}

    stub = StubLLMClient({EXTRACT_MODEL: extract_handler, GRADE_MODEL: grade_handler})
    report, graded = asyncio.run(
        run_eval(
            "ncea_l1_physics_waves",
            llm=stub,
            model_extract=EXTRACT_MODEL,
            model_grade=GRADE_MODEL,
        )
    )

    assert report.n == len(pack.gold_set)
    assert report.exact_agreement == 1.0
    assert report.quadratic_weighted_kappa == 1.0
    assert report.placeholder_warning is True  # gold set is placeholder data
    assert len(graded) == len(pack.gold_set)


def test_cambridge_pack_loads_and_bands_resolve() -> None:
    """The Cambridge A-Level pack should load and its band definition should
    resolve A*-E codes to ordinals 0-5 (and back)."""
    pack = load_pack("cambridge_a_level_physics_mechanics")
    assert pack.credential_schema == "cambridge_v2024"
    bd = pack.band_definition
    assert bd.codes() == ["E", "D", "C", "B", "A", "A*"]
    assert bd.from_str("A*") == 5
    assert bd.from_str("E") == 0
    assert bd.code_of(3) == "B"
    # Gold items should have ordinals in range.
    for g in pack.gold_set:
        assert 0 <= g.expected_band <= 5


def test_ib_pack_loads_and_bands_resolve() -> None:
    """The IB pack should load and its band definition should resolve 1-7 codes
    to ordinals 0-6 (and back)."""
    pack = load_pack("ib_physics_measurements")
    assert pack.credential_schema == "ib_v2024"
    bd = pack.band_definition
    assert bd.codes() == ["1", "2", "3", "4", "5", "6", "7"]
    assert bd.from_str("7") == 6
    assert bd.from_str("1") == 0
    assert bd.code_of(4) == "5"
    for g in pack.gold_set:
        assert 0 <= g.expected_band <= 6
