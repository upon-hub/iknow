"""Heuristic grader — guards that the offline demo grading is genuinely
answer-responsive (a strong answer beats a weak one), so demos look real.

Uses NCEA ordinal constants (0=N, 1=A, 2=M, 3=E) from the heuristic module.
"""

from __future__ import annotations

from edututor_api.llm.heuristic import A, M, N, E, score_answer


def test_correct_calculation_with_units_scores_well() -> None:
    assert score_answer("v = f λ = 2 × 3 = 6 m/s.") >= A


def test_full_linked_explanation_scores_high() -> None:
    answer = (
        "The wave slows down entering shallow water. Frequency stays constant because it "
        "is set by the source, so by v = f λ the wavelength gets shorter in proportion to "
        "the speed, which means the wavefront bends towards the normal."
    )
    assert score_answer(answer) >= M


def test_wrong_physics_tells_are_capped_low() -> None:
    assert score_answer("It bends because shallow water is heavier and the wind pushes it.") == N


def test_empty_or_trivial_is_not_achieved() -> None:
    assert score_answer("") == N
    assert score_answer("dunno") == N


def test_strong_beats_weak_monotonic() -> None:
    strong = score_answer("v = f λ = 2 × 3 = 6 m/s, so the speed is 6 metres per second.")
    weak = score_answer("the speed is fast I think")
    assert strong > weak


def test_ordinal_constants_match_legacy_enum() -> None:
    """Guard that the ordinal constants still match the old GradeBand IntEnum values,
    so mastery BAND_SCORE and the heuristic grader stay aligned."""
    from edututor_api.models.domain.marking import GradeBand

    assert N == int(GradeBand.NOT_ACHIEVED)
    assert A == int(GradeBand.ACHIEVED)
    assert M == int(GradeBand.MERIT)
    assert E == int(GradeBand.EXCELLENCE)
