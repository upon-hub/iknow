"""Weekly-rollup engine — pure, offline. Guards the Phase-2 parent surface: trajectory,
clustering, owned-this-week, intervention windows, and the score-free invariant."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from edututor_api.models.domain.marking import GradeBand
from edututor_api.models.domain.mastery import AttemptEvent, DisplayState, Hurdle, Surface
from edututor_api.models.domain.rollup import Trajectory
from edututor_api.services.rollup_engine import build_weekly_rollup

NOW = datetime(2026, 5, 30, 12, 0, tzinfo=UTC)  # a Saturday
CLUSTERS = {"wave_speed": "waves", "refraction": "waves", "reflection": "optics"}


def _ev(
    concept: str,
    hurdle: Hurdle,
    band: GradeBand,
    *,
    days_ago: float = 0.0,
    surface: Surface = Surface.CHAT,
    student: str = "s",
    session: str = "sess",
) -> AttemptEvent:
    return AttemptEvent(
        student_id=student,
        concept_id=concept,
        hurdle=hurdle,
        band=band,
        surface=surface,
        session_id=session,
        timestamp=NOW - timedelta(days=days_ago),
    )


def _owned_events(concept: str) -> list[AttemptEvent]:
    """Five strong, aged, multi-surface, spaced-retest events that yield Owned *now*:
    first seen >7d ago, but with fresh retests so the 14-day decay doesn't pull the
    score back under the gate."""
    return [
        _ev(concept, Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=10),
        _ev(concept, Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=9),
        _ev(concept, Hurdle.TRANSFER, GradeBand.EXCELLENCE, days_ago=8),
        _ev(concept, Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=1, surface=Surface.RETEST),
        _ev(concept, Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=0.5, surface=Surface.RETEST),
        _ev(concept, Hurdle.TRANSFER, GradeBand.EXCELLENCE, days_ago=0.5, surface=Surface.RETEST),
    ]


def test_empty_rollup_lists_required_concepts_as_untouched() -> None:
    rollup = build_weekly_rollup("s", [], concept_clusters=CLUSTERS, now=NOW)
    assert rollup.summary[DisplayState.UNTOUCHED.value] == len(CLUSTERS)
    assert rollup.readiness_pct == 0
    assert rollup.sessions_this_week == 0
    assert "score" not in rollup.model_dump_json()


def test_clustering_groups_concepts() -> None:
    events = [_ev("wave_speed", Hurdle.SOLVE, GradeBand.ACHIEVED)]
    rollup = build_weekly_rollup("s", events, concept_clusters=CLUSTERS, now=NOW)
    clusters = {c.cluster for c in rollup.clusters}
    assert clusters == {"waves", "optics"}


def test_owned_this_week_detected() -> None:
    events = _owned_events("wave_speed")
    rollup = build_weekly_rollup("s", events, concept_clusters=CLUSTERS, now=NOW)
    card = next(c for cl in rollup.clusters for c in cl.concepts if c.concept_id == "wave_speed")
    assert card.owned
    # First seen 10 days ago (after the 28-day comparison point) -> newly owned.
    assert "wave_speed" in rollup.owned_this_week
    assert rollup.readiness_pct > 0


def test_owned_long_ago_not_counted_this_week() -> None:
    # Owned now AND already owned at the 28-day comparison point. Because of 14-day
    # decay, all three hurdles must be fresh *at* each evaluation point, so we refresh
    # them just before the comparison (day ~30) and again recently (day ~1).
    e = "wave_speed"
    early = [  # first exposure, long ago -> first_seen well before comparison
        _ev(e, Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=70),
        _ev(e, Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=69),
        _ev(e, Hurdle.TRANSFER, GradeBand.EXCELLENCE, days_ago=68),
    ]
    before_cmp = [  # fresh just before the 28-day comparison -> owned AT comparison
        _ev(e, Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=31, surface=Surface.RETEST),
        _ev(e, Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=30, surface=Surface.RETEST),
        _ev(e, Hurdle.TRANSFER, GradeBand.EXCELLENCE, days_ago=30, surface=Surface.RETEST),
    ]
    recent = [  # fresh now -> still owned today
        _ev(e, Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=2, surface=Surface.RETEST),
        _ev(e, Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=2, surface=Surface.RETEST),
        _ev(e, Hurdle.TRANSFER, GradeBand.EXCELLENCE, days_ago=2, surface=Surface.RETEST),
    ]
    rollup = build_weekly_rollup(
        "s", early + before_cmp + recent, concept_clusters=CLUSTERS, now=NOW
    )
    card = next(c for cl in rollup.clusters for c in cl.concepts if c.concept_id == e)
    assert card.owned
    # Already owned at the comparison point -> not "newly owned this week".
    assert e not in rollup.owned_this_week


def test_trajectory_improving_when_state_rises() -> None:
    # Weak long ago, strong recently -> state rank goes up -> improving.
    events = [
        _ev("refraction", Hurdle.SOLVE, GradeBand.ACHIEVED, days_ago=35),
        _ev("refraction", Hurdle.SOLVE, GradeBand.EXCELLENCE, days_ago=1),
        _ev("refraction", Hurdle.EXPLAIN, GradeBand.EXCELLENCE, days_ago=1),
        _ev("refraction", Hurdle.TRANSFER, GradeBand.EXCELLENCE, days_ago=1),
    ]
    rollup = build_weekly_rollup("s", events, concept_clusters=CLUSTERS, now=NOW)
    card = next(c for cl in rollup.clusters for c in cl.concepts if c.concept_id == "refraction")
    assert card.trajectory is Trajectory.IMPROVING


def test_intervention_window_flagged_for_at_risk() -> None:
    events = [_ev("reflection", Hurdle.SOLVE, GradeBand.ACHIEVED)]  # low score -> At Risk
    rollup = build_weekly_rollup("s", events, concept_clusters=CLUSTERS, now=NOW)
    assert "reflection" in rollup.intervention_windows
    card = next(c for cl in rollup.clusters for c in cl.concepts if c.concept_id == "reflection")
    assert card.is_intervention_window


def test_sessions_this_week_vs_total() -> None:
    events = [
        _ev("wave_speed", Hurdle.SOLVE, GradeBand.MERIT, days_ago=0.2, session="this_week"),
        _ev("wave_speed", Hurdle.EXPLAIN, GradeBand.MERIT, days_ago=20, session="old"),
    ]
    rollup = build_weekly_rollup("s", events, concept_clusters=CLUSTERS, now=NOW)
    assert rollup.total_sessions == 2
    assert rollup.sessions_this_week == 1


def test_other_students_events_excluded() -> None:
    events = [
        _ev("wave_speed", Hurdle.SOLVE, GradeBand.MERIT, student="s"),
        _ev("wave_speed", Hurdle.SOLVE, GradeBand.MERIT, student="other"),
    ]
    rollup = build_weekly_rollup("s", events, concept_clusters=CLUSTERS, now=NOW)
    assert rollup.total_sessions == 1
