"""Metric correctness — pure, offline, no LLM. These guard the statistic that the
whole 'can we trust marking' decision rests on, so they must be exact.

Uses NCEA ordinals (0=N, 1=A, 2=M, 3=E) directly as ints, matching the new
data-driven band model. The CREDENTIAL_SCHEMAS registry supplies the
GradeBandDefinition used by compute_report for code lookups.
"""

from __future__ import annotations

import math

from edututor_api.models.domain.marking import (
    CREDENTIAL_SCHEMAS,
    GoldItem,
    GradedItem,
    MarkingResult,
)
from edututor_api.services.marking_eval import compute_report, quadratic_weighted_kappa

# NCEA ordinals.
N, A, M, E = 0, 1, 2, 3
BAND_DEF = CREDENTIAL_SCHEMAS["ncea_v2024"]


def _graded(expected: int, predicted: int, _id: str = "x") -> GradedItem:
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
    pairs = [(N, N), (M, M), (E, E)]
    assert quadratic_weighted_kappa(pairs, num_bands=BAND_DEF.num_bands) == 1.0


def test_gross_disagreement_penalised_more_than_adjacent() -> None:
    base = [(b, b) for b in (N, A, M, E)] * 3
    adjacent = base + [(M, E)]
    gross = base + [(N, E)]
    adjacent_kappa = quadratic_weighted_kappa(adjacent, num_bands=BAND_DEF.num_bands)
    gross_kappa = quadratic_weighted_kappa(gross, num_bands=BAND_DEF.num_bands)
    assert adjacent_kappa > gross_kappa


def test_empty_is_zero() -> None:
    assert quadratic_weighted_kappa([], num_bands=BAND_DEF.num_bands) == 0.0


def test_report_counts_and_rates() -> None:
    graded = [
        _graded(A, A, "g1"),
        _graded(A, M, "g2"),  # adjacent miss
        _graded(E, E, "g3"),
        _graded(N, E, "g4"),  # gross miss
    ]
    report = compute_report(graded, any_placeholder=False, band_def=BAND_DEF)

    assert report.n == 4
    assert math.isclose(report.exact_agreement, 0.5)
    assert math.isclose(report.adjacent_agreement, 0.75)  # 3 of 4 within one band
    assert report.confusion["A"]["M"] == 1
    assert report.confusion["N"]["E"] == 1
    assert math.isclose(report.per_band_recall["A"], 0.5)
    assert report.per_band_recall["M"] != report.per_band_recall["M"]  # NaN: no M in gold


def test_trust_gate_is_strict() -> None:
    good = [_graded(b, b, f"g{i}") for i, b in enumerate([N, A, M, E] * 5)]
    assert compute_report(good, any_placeholder=False, band_def=BAND_DEF).passes()

    sloppy = [_graded(M, A, f"s{i}") for i in range(10)]
    assert not compute_report(sloppy, any_placeholder=False, band_def=BAND_DEF).passes()
