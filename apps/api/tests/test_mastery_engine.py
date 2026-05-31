"""Mastery engine — pure, deterministic, offline. Guards the scoring model and the
'Owned' gate, both of which are domain invariants (CLAUDE.md)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from edututor_api.models.domain.marking import GradeBand
from edututor_api.models.domain.mastery import AttemptEvent, DisplayState, Hurdle, Surface
from edututor_api.services.mastery_engine import project_concept

NOW = datetime(2026, 5, 30, tzinfo=UTC)
CONCEPT = "wave_speed"


def _ev(
    hurdle: Hurdle,
    band: GradeBand,
    *,
    days_ago: float = 0.0,
    surface: Surface = Surface.CHAT,
) -> AttemptEvent:
    return AttemptEvent(
        student_id="s",
        concept_id=CONCEPT,
        hurdle=hurdle,
        band=band,
        surface=surface,
        session_id="sess",
        timestamp=NOW - timedelta(days=days_ago),
    )


def test_untouched_when_no_events() -> None:
    m = project_concept(CONCEPT, [], now=NOW)
    assert m.display_state is DisplayState.UNTOUCHED
    assert m.score == 0.0
    assert not m.owned


def test_three_hurdle_weighting() -> None:
    # All Excellence today: each hurdle = 1.0, no decay -> score = 0.3+0.4+0.3 = 1.0
    events = [
        _ev(Hurdle.SOLVE, GradeBand.EXCELLENCE),
        _ev(Hurdle.EXPLAIN, GradeBand.EXCELLENCE),
        _ev(Hurdle.TRANSFER, GradeBand.EXCELLENCE),
    ]
    m = project_concept(CONCEPT, events, now=NOW)
    assert abs(m.score - 1.0) < 1e-9


def test_decay_reduces_score_over_time() -> None:
    fresh = project_concept(CONCEPT, [_ev(Hurdle.SOLVE, GradeBand.EXCELLENCE)], now=NOW)
    old = project_concept(
        CONCEPT, [_ev(Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=14.0)], now=NOW
    )
    # 14-day half-life: a 14-day-old Solve should be worth half of a fresh one.
    assert abs(old.score - fresh.score / 2) < 1e-9


def test_latest_attempt_per_hurdle_wins() -> None:
    events = [
        _ev(Hurdle.SOLVE, GradeBand.NOT_ACHIEVED, days_ago=3.0),
        _ev(Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=0.0),  # later, should win
    ]
    m = project_concept(CONCEPT, events, now=NOW)
    assert m.hurdle_scores[Hurdle.SOLVE] == 1.0


def test_owned_gate_requires_all_conditions() -> None:
    # Strong, broad, aged, retested evidence -> Owned.
    events = [
        _ev(Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=10.0),
        _ev(Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=9.0),
        _ev(Hurdle.TRANSFER, GradeBand.EXCELLENCE, days_ago=8.0),
        # spaced retest: >=7 days after first-seen (10d ago) and >= Merit
        _ev(Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=1.0, surface=Surface.RETEST),
        _ev(Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=0.5, surface=Surface.RETEST),
    ]
    m = project_concept(CONCEPT, events, now=NOW)
    assert m.attempts >= 5
    assert m.distinct_surfaces >= 2
    assert m.days_since_first_seen is not None and m.days_since_first_seen >= 7.0
    assert m.passed_spaced_retest
    assert m.owned
    assert m.display_state is DisplayState.OWNED


def test_not_owned_without_second_surface() -> None:
    # Same strength but single surface -> gate fails on distinct_surfaces.
    events = [
        _ev(Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=10.0),
        _ev(Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=9.0),
        _ev(Hurdle.TRANSFER, GradeBand.EXCELLENCE, days_ago=8.0),
        _ev(Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=1.0),
        _ev(Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=0.5),
    ]
    m = project_concept(CONCEPT, events, now=NOW)
    assert m.distinct_surfaces == 1
    assert not m.owned


def test_at_risk_below_consolidating_threshold() -> None:
    m = project_concept(CONCEPT, [_ev(Hurdle.SOLVE, GradeBand.ACHIEVED)], now=NOW)
    # Only Solve hurdle (0.3 weight) at 0.55 competence -> ~0.165 < 0.5
    assert m.display_state is DisplayState.AT_RISK
