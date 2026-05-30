"""Heuristic grader — guards that the offline demo grading is genuinely
answer-responsive (a strong answer beats a weak one), so demos look real."""

from __future__ import annotations

from edututor_api.llm.heuristic import score_answer
from edututor_api.models.domain.marking import GradeBand


def test_correct_calculation_with_units_scores_well() -> None:
    assert score_answer("v = f λ = 2 × 3 = 6 m/s.") >= GradeBand.ACHIEVED


def test_full_linked_explanation_scores_high() -> None:
    answer = (
        "The wave slows down entering shallow water. Frequency stays constant because it "
        "is set by the source, so by v = f λ the wavelength gets shorter in proportion to "
        "the speed, which means the wavefront bends towards the normal."
    )
    assert score_answer(answer) >= GradeBand.MERIT


def test_wrong_physics_tells_are_capped_low() -> None:
    assert score_answer("It bends because shallow water is heavier and the wind pushes it.") == (
        GradeBand.NOT_ACHIEVED
    )


def test_empty_or_trivial_is_not_achieved() -> None:
    assert score_answer("") == GradeBand.NOT_ACHIEVED
    assert score_answer("dunno") == GradeBand.NOT_ACHIEVED


def test_strong_beats_weak_monotonic() -> None:
    strong = score_answer("v = f λ = 2 × 3 = 6 m/s, so the speed is 6 metres per second.")
    weak = score_answer("the speed is fast I think")
    assert strong > weak
