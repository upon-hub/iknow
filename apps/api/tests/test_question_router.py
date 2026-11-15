"""Question → course auto-routing: pure, offline, guards the free-ask entry point.

These tests lock the heuristic router's behaviour so the "just type a question"
experience routes kids to the right course without a live LLM.
"""

from __future__ import annotations

from edututor_api.curriculum.pack import load_pack
from edututor_api.services.question_router import (
    best_concept,
    heuristic_route,
    score_pack,
)


def _pack(pack_id: str):
    return load_pack(pack_id)


ALGEBRA = _pack("ncea_l1_math_algebra")
WAVES = _pack("ncea_l1_physics_waves")
IGCSE_WAVES = _pack("cambridge_igcse_physics_waves")
BIOLOGY = _pack("cambridge_igcse_science_biology")
ELECTRICITY = _pack("ncea_l1_physics_electricity")
MECHANICS = _pack("ncea_l1_physics_mechanics")

_ALL = [ALGEBRA, WAVES, IGCSE_WAVES, BIOLOGY, ELECTRICITY, MECHANICS]


def test_route_solve_for_x_lands_in_algebra() -> None:
    hit = heuristic_route("how do I solve for x in 2x + 3 = 7", _ALL, [])
    assert hit is not None
    assert _pack(hit["pack_id"]).cluster == "algebra"


def test_route_heart_question_lands_in_biology() -> None:
    hit = heuristic_route(
        "how does the heart pump blood around the body", _ALL, []
    )
    assert hit is not None
    assert _pack(hit["pack_id"]).cluster == "biology"


def test_route_wavelength_lands_in_waves() -> None:
    hit = heuristic_route(
        "what is the wavelength if the frequency is 5 Hz and wave speed is 15",
        _ALL,
        [],
    )
    assert hit is not None
    assert _pack(hit["pack_id"]).cluster == "waves"


def test_route_circuit_lands_in_electricity() -> None:
    hit = heuristic_route(
        "explain current, voltage and resistance in a series circuit",
        _ALL,
        [],
    )
    assert hit is not None
    assert _pack(hit["pack_id"]).cluster == "electricity"


def test_selected_pack_is_preferred_on_ties() -> None:
    # Two mechanics packs; the student selected one, so a mechanics question
    # should land in *their* pack rather than the arbitrary other one.
    camb_mech = _pack("cambridge_igcse_physics_mechanics")
    selected = [camb_mech.pack_id]
    hit = heuristic_route(
        "what is newton's second law and how do I use F = ma",
        [MECHANICS, camb_mech],
        selected,
    )
    assert hit is not None
    assert hit["pack_id"] == camb_mech.pack_id
    assert hit["is_selected"] is True


def test_vague_question_returns_none_for_llm_fallback() -> None:
    hit = heuristic_route("zzzz qqqq xyzzy blah", [ALGEBRA, WAVES], [])
    assert hit is None


def test_best_concept_picks_matching_concept() -> None:
    c = best_concept("what is the wave speed formula", IGCSE_WAVES)
    assert c
    assert c in IGCSE_WAVES.concepts


def test_score_pack_normalises_short_questions() -> None:
    short = score_pack("heart", BIOLOGY)
    long = score_pack("can you please help me understand the heart", BIOLOGY)
    assert short > 0.0
    assert long > 0.0
