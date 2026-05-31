"""Weekly-rollup engine — Phase 2 parent visibility.

Builds the parent dashboard from the event store: multi-concept, grouped by cluster,
with a trajectory (improving / steady / slipping / new) computed by re-projecting
mastery *as of* a past comparison point and comparing display states.

Pure projection over events — no cache, no DB. Honours every parent-facing invariant
(no score, weekly only, intervention-window framing).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from edututor_api.models.domain.mastery import AttemptEvent, DisplayState
from edututor_api.models.domain.rollup import (
    ClusterRollup,
    ConceptCard,
    Trajectory,
    WeeklyRollup,
)
from edututor_api.services.mastery_engine import project_concept

# Ordinal rank of display states, for trajectory comparison.
_STATE_RANK: dict[DisplayState, int] = {
    DisplayState.UNTOUCHED: 0,
    DisplayState.AT_RISK: 1,
    DisplayState.CONSOLIDATING: 2,
    DisplayState.OWNED: 3,
}

COMPARISON_WINDOW_DAYS = 28  # "vs 4 weeks ago" (BUILD_ROADMAP Phase 2)
WEEK_DAYS = 7


def _week_start(now: datetime) -> datetime:
    """Most recent Monday 00:00 (NZ school week)."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight - timedelta(days=midnight.weekday())


def _trajectory(
    concept_id: str, events: list[AttemptEvent], now: datetime, comparison: datetime
) -> Trajectory:
    current = project_concept(concept_id, events, now=now)
    if current.attempts == 0:
        return Trajectory.NEW

    past_events = [e for e in events if e.timestamp <= comparison]
    if not past_events:
        return Trajectory.NEW

    past = project_concept(concept_id, past_events, now=comparison)
    now_rank = _STATE_RANK[current.display_state]
    past_rank = _STATE_RANK[past.display_state]
    if now_rank > past_rank:
        return Trajectory.IMPROVING
    if now_rank < past_rank:
        return Trajectory.SLIPPING
    return Trajectory.STEADY


def build_weekly_rollup(
    student_id: str,
    events: list[AttemptEvent],
    *,
    concept_clusters: dict[str, str],
    now: datetime | None = None,
) -> WeeklyRollup:
    """Build the parent rollup. ``concept_clusters`` maps concept_id -> cluster name
    (from the curriculum pack), so concepts the student has touched are grouped even
    if some required concepts are still untouched."""
    now = now or datetime.now(UTC)
    week_start = _week_start(now)
    comparison = now - timedelta(days=COMPARISON_WINDOW_DAYS)

    seen_concepts = {e.concept_id for e in events if e.student_id == student_id}
    all_concepts = sorted(seen_concepts | set(concept_clusters))
    student_events = [e for e in events if e.student_id == student_id]

    summary = {s.value: 0 for s in DisplayState}
    owned_this_week: list[str] = []
    intervention_windows: list[str] = []
    by_cluster: dict[str, list[ConceptCard]] = {}

    for concept_id in all_concepts:
        m = project_concept(concept_id, student_events, now=now)
        traj = _trajectory(concept_id, student_events, now, comparison)
        summary[m.display_state.value] += 1

        intervention = m.display_state is DisplayState.AT_RISK or traj is Trajectory.SLIPPING
        if intervention and m.attempts > 0:
            intervention_windows.append(concept_id)

        # "Owned this week" = owned now, but not yet owned at the comparison point.
        if m.owned:
            past_events = [e for e in student_events if e.timestamp <= comparison]
            past_owned = (
                project_concept(concept_id, past_events, now=comparison).owned
                if past_events
                else False
            )
            if not past_owned:
                owned_this_week.append(concept_id)

        cluster = concept_clusters.get(concept_id, "uncategorised")
        by_cluster.setdefault(cluster, []).append(
            ConceptCard(
                concept_id=concept_id,
                cluster=cluster,
                display_state=m.display_state,
                trajectory=traj,
                attempts=m.attempts,
                owned=m.owned,
                is_intervention_window=intervention and m.attempts > 0,
            )
        )

    clusters = [_cluster_rollup(name, cards) for name, cards in sorted(by_cluster.items())]
    total_concepts = sum(c.total_count for c in clusters)
    total_owned = sum(c.owned_count for c in clusters)
    readiness = round(100 * total_owned / total_concepts) if total_concepts else 0

    week_events = [e for e in student_events if e.timestamp >= week_start]
    return WeeklyRollup(
        student_id=student_id,
        generated_at=now,
        week_start=week_start,
        summary=summary,
        total_sessions=len({e.session_id for e in student_events}),
        sessions_this_week=len({e.session_id for e in week_events}),
        clusters=clusters,
        owned_this_week=owned_this_week,
        intervention_windows=intervention_windows,
        readiness_pct=readiness,
    )


def _cluster_rollup(name: str, cards: list[ConceptCard]) -> ClusterRollup:
    owned = sum(1 for c in cards if c.owned)
    total = len(cards)
    return ClusterRollup(
        cluster=name,
        concepts=sorted(cards, key=lambda c: c.concept_id),
        owned_count=owned,
        total_count=total,
        readiness_pct=round(100 * owned / total) if total else 0,
    )
