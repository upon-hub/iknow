"""Mastery engine — deterministic projection from the event store.

Given a flat list of attempt events for one concept, computes the mastery score and
the parent-facing display state. Pure and deterministic (same events + same `now` ->
same result), which is what makes the mastery-engine-debugger's replay possible.

Scoring model:
  * Per hurdle, take the most recent attempt's band (ordinal) -> competence in [0,1],
    then apply exponential decay (14-day half-life) on the age of that attempt.
  * mastery = sum(weight[h] * decayed_score[h]) over the three hurdles.
  * "Owned" gate (all must hold): score >= 0.85 AND attempts >= 5 AND
    distinct surfaces >= 2 AND >= 7 days since first seen AND passed spaced retest.

Band ordinals are interpreted per credential schema: NCEA uses a fixed map
(0->0.0, 1->0.55, 2->0.8, 3->1.0); other schemas normalise linearly
(ordinal / (num_bands - 1)).
"""

from __future__ import annotations

from datetime import UTC, datetime

from edututor_api.models.domain.marking import CREDENTIAL_SCHEMAS, GradeBandDefinition
from edututor_api.models.domain.mastery import (
    DEFAULT_BAND_SCORE,
    DECAY_HALF_LIFE_DAYS,
    HURDLE_WEIGHTS,
    AttemptEvent,
    ConceptMastery,
    DisplayState,
    Hurdle,
)

OWNED_MIN_SCORE = 0.85
OWNED_MIN_ATTEMPTS = 5
OWNED_MIN_SURFACES = 2
OWNED_MIN_DAYS = 7.0
CONSOLIDATING_MIN_SCORE = 0.5
RETEST_MIN_GAP_DAYS = 7.0
RETEST_MIN_COMPETENCE = 0.8  # ~Merit-level; a retest must still earn at least this


def _competence(band: int, schema: GradeBandDefinition) -> float:
    """Map a band ordinal to a [0,1] competence score for the given schema.

    NCEA uses the fixed DEFAULT_BAND_SCORE (so existing behaviour is preserved
    exactly). Other schemas normalise linearly: ordinal / (num_bands - 1)."""
    if schema.schema_name == "ncea_v2024" and band in DEFAULT_BAND_SCORE:
        return DEFAULT_BAND_SCORE[band]
    max_ord = schema.max_ordinal
    if max_ord <= 0:
        return 1.0 if band >= 1 else 0.0
    return band / max_ord


def _schema_for(name: str) -> GradeBandDefinition:
    return CREDENTIAL_SCHEMAS.get(name) or CREDENTIAL_SCHEMAS["ncea_v2024"]


def _decay(score: float, age_days: float) -> float:
    return float(score * (0.5 ** (age_days / DECAY_HALF_LIFE_DAYS)))


def _passed_spaced_retest(events: list[AttemptEvent], first_seen: datetime) -> bool:
    """A retest counts if it happened >= 7 days after first exposure and earned at
    least ~Merit — i.e. the student still has it after a gap, not just in the moment."""
    for e in events:
        gap = (e.timestamp - first_seen).total_seconds() / 86400.0
        schema = _schema_for(e.schema_name)
        if gap >= RETEST_MIN_GAP_DAYS and _competence(e.band, schema) >= RETEST_MIN_COMPETENCE:
            return True
    return False


def project_concept(
    concept_id: str, events: list[AttemptEvent], *, now: datetime | None = None
) -> ConceptMastery:
    now = now or datetime.now(UTC)
    scoped = sorted((e for e in events if e.concept_id == concept_id), key=lambda e: e.timestamp)

    if not scoped:
        return ConceptMastery(
            concept_id=concept_id,
            score=0.0,
            display_state=DisplayState.UNTOUCHED,
            attempts=0,
            distinct_surfaces=0,
            days_since_first_seen=None,
            passed_spaced_retest=False,
            owned=False,
            hurdle_scores={},
        )

    first_seen = scoped[0].timestamp
    days_since = (now - first_seen).total_seconds() / 86400.0

    # Most recent attempt per hurdle, decayed by its age.
    latest_by_hurdle: dict[Hurdle, AttemptEvent] = {}
    for e in scoped:
        latest_by_hurdle[e.hurdle] = e  # scoped is time-sorted, so last write wins

    hurdle_scores: dict[Hurdle, float] = {}
    score = 0.0
    for hurdle, weight in HURDLE_WEIGHTS.items():
        attempt = latest_by_hurdle.get(hurdle)
        if attempt is None:
            hurdle_scores[hurdle] = 0.0
            continue
        age = (now - attempt.timestamp).total_seconds() / 86400.0
        schema = _schema_for(attempt.schema_name)
        decayed = _decay(_competence(attempt.band, schema), age)
        hurdle_scores[hurdle] = decayed
        score += weight * decayed

    distinct_surfaces = len({e.surface for e in scoped})
    passed_retest = _passed_spaced_retest(scoped, first_seen)

    owned = (
        score >= OWNED_MIN_SCORE
        and len(scoped) >= OWNED_MIN_ATTEMPTS
        and distinct_surfaces >= OWNED_MIN_SURFACES
        and days_since >= OWNED_MIN_DAYS
        and passed_retest
    )

    return ConceptMastery(
        concept_id=concept_id,
        score=score,
        display_state=_display_state(score, owned, len(scoped)),
        attempts=len(scoped),
        distinct_surfaces=distinct_surfaces,
        days_since_first_seen=days_since,
        passed_spaced_retest=passed_retest,
        owned=owned,
        hurdle_scores=hurdle_scores,
    )


def _display_state(score: float, owned: bool, attempts: int) -> DisplayState:
    """Categorical, parent-safe. Raw score is never surfaced."""
    if owned:
        return DisplayState.OWNED
    if attempts == 0:
        return DisplayState.UNTOUCHED
    if score >= CONSOLIDATING_MIN_SCORE:
        return DisplayState.CONSOLIDATING
    return DisplayState.AT_RISK
