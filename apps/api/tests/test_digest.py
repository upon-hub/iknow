"""Digest renderer — content correctness and the no-score invariant."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from edututor_api.models.domain.marking import GradeBand
from edututor_api.models.domain.mastery import AttemptEvent, Hurdle, Surface
from edututor_api.models.domain.rollup import WeeklyRollup
from edututor_api.services.digest import render_html, render_text
from edututor_api.services.rollup_engine import build_weekly_rollup

NOW = datetime(2026, 5, 30, 12, 0, tzinfo=UTC)
CLUSTERS = {"wave_speed": "waves", "reflection": "optics"}


def _rollup(events: list[AttemptEvent]) -> WeeklyRollup:
    return build_weekly_rollup("student_a", events, concept_clusters=CLUSTERS, now=NOW)


def _ev(concept: str, hurdle: Hurdle, band: GradeBand, days_ago: float = 0.0) -> AttemptEvent:
    return AttemptEvent(
        student_id="student_a",
        concept_id=concept,
        hurdle=hurdle,
        band=band,
        surface=Surface.CHAT,
        session_id="sess",
        timestamp=NOW - timedelta(days=days_ago),
    )


def test_text_digest_has_headline_and_no_score() -> None:
    rollup = _rollup([_ev("wave_speed", Hurdle.SOLVE, GradeBand.MERIT)])
    text = render_text(rollup)
    assert "EduTutor" in text
    assert "Weekly" in text
    # No numeric mastery score anywhere in the parent digest.
    assert "0." not in text or "%" in text  # percentages allowed; raw 0.x scores not
    assert "score" not in text.lower()


def test_html_digest_renders_states_without_score() -> None:
    rollup = _rollup(
        [
            _ev("wave_speed", Hurdle.SOLVE, GradeBand.EXCELLENCE),
            _ev("reflection", Hurdle.SOLVE, GradeBand.ACHIEVED),
        ]
    )
    html = render_html(rollup)
    assert "<table" in html
    assert "Consolidating" in html or "At Risk" in html or "Owned" in html
    assert "mastery score" not in html.lower()


def test_intervention_window_framed_positively() -> None:
    rollup = _rollup([_ev("reflection", Hurdle.SOLVE, GradeBand.ACHIEVED)])
    text = render_text(rollup)
    # Negative state is framed as a chance to step in early, not as a failure.
    assert "intervention" in text.lower()
    assert "step in" in text.lower()
    assert "fail" not in text.lower()
