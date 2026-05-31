"""Parent weekly-rollup domain models (Pydantic v2).

Parent-facing surface. Hard invariants (CLAUDE.md):
  * weekly rollups only — never per-session, never per-question detail;
  * categorical state only — the raw mastery score is never present here;
  * negative states are framed as "intervention windows", not failures.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

from edututor_api.models.domain.mastery import DisplayState


class Trajectory(StrEnum):
    """Direction of travel for a concept vs the comparison point (default: 4 weeks ago)."""

    IMPROVING = "improving"
    STEADY = "steady"
    SLIPPING = "slipping"
    NEW = "new"


class ConceptCard(BaseModel):
    """One concept on the parent dashboard. No score, no per-attempt detail."""

    concept_id: str
    cluster: str
    display_state: DisplayState
    trajectory: Trajectory
    attempts: int
    owned: bool
    is_intervention_window: bool  # At Risk / slipping -> a window to act, not a failure


class ClusterRollup(BaseModel):
    """A concept-cluster grouping (e.g. 'waves'), with an E-level readiness percentage."""

    cluster: str
    concepts: list[ConceptCard]
    owned_count: int
    total_count: int
    readiness_pct: int  # concepts owned / total required, as a whole-number percent


class WeeklyRollup(BaseModel):
    """The whole parent view for one student for the week."""

    student_id: str
    generated_at: datetime
    week_start: datetime
    summary: dict[str, int]  # DisplayState value -> count
    total_sessions: int
    sessions_this_week: int
    clusters: list[ClusterRollup]
    owned_this_week: list[str]  # concept_ids newly owned since the comparison point
    intervention_windows: list[str]  # concept_ids needing attention
    readiness_pct: int  # overall E-level readiness across all concepts

    def headline(self) -> str:
        """One-line answer to 'is this working?' — the 30-second read."""
        if self.owned_this_week:
            return f"{len(self.owned_this_week)} concept(s) reached Owned this week."
        if self.intervention_windows:
            return f"{len(self.intervention_windows)} concept(s) in an intervention window."
        if self.sessions_this_week == 0:
            return "No sessions this week — a gentle nudge may help."
        return "Steady progress — consolidating."
