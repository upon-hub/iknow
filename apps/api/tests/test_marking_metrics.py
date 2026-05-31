"""Metric correctness — pure, offline, no LLM. These guard the statistic that the
whole 'can we trust marking' decision rests on, so they must be exact."""

from __future__ import annotations

import math

from edututor_api.models.domain.marking import (
    GoldItem,
    GradeBand,
    GradedItem,
    MarkingResult,
)
from edututor_api.services.marking_eval import compute_report, quadratic_weighted_kappa

B = GradeBand


def _graded(expected: GradeBand, predicted: GradeBand, _id: str = "x") -> GradedItem:
    return GradedItem(
        item=GoldItem(
            id=_id,
            concept="c",
            question="q",
            student_answer="a",
            expected_band=expected,
            source="verified",
        ),
        predicted=MarkingResult(band=predicted, reasoning="", confidence=1.0),
    )


def test_perfect_agreement_kappa_is_one() -> None:
    pairs = [(B.NOT_ACHIEVED, B.NOT_ACHIEVED), (B.MERIT, B.MERIT), (B.EXCELLENCE, B.EXCELLENCE)]
    assert quadratic_weighted_kappa(pairs) == 1.0


def test_gross_disagreement_penalised_more_than_adjacent() -> None:
    base = [(b, b) for b in (B.NOT_ACHIEVED, B.ACHIEVED, B.MERIT, B.EXCELLENCE)] * 3
    adjacent = base + [(B.MERIT, B.EXCELLENCE)]
    gross = base + [(B.NOT_ACHIEVED, B.EXCELLENCE)]
    assert quadratic_weighted_kappa(adjacent) > quadratic_weighted_kappa(gross)


def test_empty_is_zero() -> None:
    assert quadratic_weighted_kappa([]) == 0.0


def test_report_counts_and_rates() -> None:
    graded = [
        _graded(B.ACHIEVED, B.ACHIEVED, "g1"),
        _graded(B.ACHIEVED, B.MERIT, "g2"),  # adjacent miss
        _graded(B.EXCELLENCE, B.EXCELLENCE, "g3"),
        _graded(B.NOT_ACHIEVED, B.EXCELLENCE, "g4"),  # gross miss
    ]
    report = compute_report(graded, any_placeholder=False)

    assert report.n == 4
    assert math.isclose(report.exact_agreement, 0.5)
    assert math.isclose(report.adjacent_agreement, 0.75)  # 3 of 4 within one band
    assert report.confusion["A"]["M"] == 1
    assert report.confusion["N"]["E"] == 1
    assert math.isclose(report.per_band_recall["A"], 0.5)
    assert report.per_band_recall["M"] != report.per_band_recall["M"]  # NaN: no M in gold


def test_trust_gate_is_strict() -> None:
    good = [_graded(b, b, f"g{i}") for i, b in enumerate(list(B) * 5)]
    assert compute_report(good, any_placeholder=False).passes()

    sloppy = [_graded(B.MERIT, B.ACHIEVED, f"s{i}") for i in range(10)]
    assert not compute_report(sloppy, any_placeholder=False).passes()
