"""AI token metering: recording, aggregation, and quota state.

Every call that leaves ``llm/client.py`` lands here as one row. Where the
provider reports real token counts we store those; where it cannot (the offline
heuristic, or a provider response without a usage block) we store an estimate
and flag the row, so a report never silently mixes measured and guessed numbers.

Credits apply the modality multipliers from the credit economy (text 1x, voice
10x, vision 5x, essay 15x, scholarship 3x), which is what a plan's allowance is
denominated in.

Recording must never break a tutoring turn: :func:`record_usage` swallows and
logs its own failures.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from edututor_api.models.domain.administration import (
    QuotaState,
    SubscriptionStatus,
    UsageReport,
    UsageTotals,
    credit_multiplier,
)
from edututor_api.security.pii import mask_email
from edututor_api.storage import user_db

_logger = logging.getLogger("iknow.usage")

# Rough token estimate when a provider reports nothing. Deliberately crude — it
# exists so unmetered paths still show up in reports, not to be billed on.
_CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    """Character-count estimate, used only when real counts are unavailable."""

    return max(1, len(text or "") // _CHARS_PER_TOKEN)


async def record_usage(
    *,
    user_id: str | None,
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    surface: str = "text",
    operation: str = "chat",
    pack_id: str | None = None,
    estimated: bool = False,
    cost_usd: float | None = None,
) -> None:
    """Append one usage row. Never raises."""

    try:
        multiplier = credit_multiplier(surface)
        credits = (input_tokens + output_tokens) * multiplier
        resolved_cost = cost_usd
        if resolved_cost is None:
            resolved_cost = await _cost_for(user_id, input_tokens, output_tokens)
        async with user_db.connect() as db:
            await db.execute(
                """
                INSERT INTO token_usage (
                    id, user_id, occurred_at, provider, model, surface, operation,
                    pack_id, input_tokens, output_tokens, credits, cost_usd, estimated
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    f"usg_{uuid4().hex[:16]}",
                    user_id,
                    datetime.now(UTC).isoformat(),
                    provider,
                    model,
                    surface,
                    operation,
                    pack_id,
                    int(input_tokens),
                    int(output_tokens),
                    float(credits),
                    float(resolved_cost),
                    int(estimated),
                ),
            )
            await db.commit()
    except Exception as exc:  # noqa: BLE001 — metering must not break a lesson
        _logger.warning("token usage not recorded: %s", exc)


async def _cost_for(user_id: str | None, input_tokens: int, output_tokens: int) -> float:
    """Price the call using whichever model profile applies to the user."""

    try:
        from edututor_api.services.runtime_config import resolve_model_profile

        profile = await resolve_model_profile(user_id)
    except Exception:  # noqa: BLE001 — pricing is best-effort
        return 0.0
    return profile.cost_usd(input_tokens, output_tokens) if profile else 0.0


# --- aggregation -------------------------------------------------------------

_TOTALS_SELECT = """
    COUNT(*)                         AS calls,
    COALESCE(SUM(input_tokens),  0)  AS input_tokens,
    COALESCE(SUM(output_tokens), 0)  AS output_tokens,
    COALESCE(SUM(credits),       0)  AS credits,
    COALESCE(SUM(cost_usd),      0)  AS cost_usd,
    COALESCE(SUM(estimated),     0)  AS estimated_calls
"""


def _totals_from_row(row: Any, key: str = "", label: str = "") -> UsageTotals:
    input_tokens = int(row["input_tokens"])
    output_tokens = int(row["output_tokens"])
    return UsageTotals(
        key=key,
        label=label,
        calls=int(row["calls"]),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
        credits=round(float(row["credits"]), 3),
        cost_usd=round(float(row["cost_usd"]), 6),
        estimated_calls=int(row["estimated_calls"]),
    )


async def build_usage_report(
    *, since: datetime, until: datetime, limit: int = 50
) -> UsageReport:
    """Overall spend plus per-user, per-model, per-surface and daily breakdowns.

    User rows carry masked emails: an admin reading a spend report does not need
    the raw address, and the report is the artefact most likely to be exported.
    """

    lo, hi = since.isoformat(), until.isoformat()
    window = "occurred_at >= ? AND occurred_at < ?"

    async with user_db.connect() as db:
        cur = await db.execute(
            f"SELECT {_TOTALS_SELECT} FROM token_usage WHERE {window}", (lo, hi)
        )
        overall_row = await cur.fetchone()
        overall = _totals_from_row(overall_row, key="overall", label="All usage")

        cur = await db.execute(
            f"""
            SELECT u.user_id AS user_id, users.email AS email, users.name AS name, {_TOTALS_SELECT}
              FROM token_usage u
              LEFT JOIN users ON users.id = u.user_id
             WHERE {window}
             GROUP BY u.user_id
             ORDER BY credits DESC
             LIMIT ?
            """,
            (lo, hi, limit),
        )
        by_user = [
            _totals_from_row(
                row,
                key=str(row["user_id"] or "system"),
                label=mask_email(row["email"]) if row["email"] else "system / unauthenticated",
            )
            for row in await cur.fetchall()
        ]

        cur = await db.execute(
            f"""
            SELECT model, provider, {_TOTALS_SELECT}
              FROM token_usage WHERE {window}
             GROUP BY model, provider ORDER BY credits DESC LIMIT ?
            """,
            (lo, hi, limit),
        )
        by_model = [
            _totals_from_row(
                row, key=str(row["model"]), label=f"{row['provider']} · {row['model']}"
            )
            for row in await cur.fetchall()
        ]

        cur = await db.execute(
            f"""
            SELECT surface, {_TOTALS_SELECT}
              FROM token_usage WHERE {window} GROUP BY surface ORDER BY credits DESC
            """,
            (lo, hi),
        )
        by_surface = [
            _totals_from_row(row, key=str(row["surface"]), label=str(row["surface"]))
            for row in await cur.fetchall()
        ]

        cur = await db.execute(
            f"""
            SELECT substr(occurred_at, 1, 10) AS day, {_TOTALS_SELECT}
              FROM token_usage WHERE {window} GROUP BY day ORDER BY day
            """,
            (lo, hi),
        )
        by_day = [
            _totals_from_row(row, key=str(row["day"]), label=str(row["day"]))
            for row in await cur.fetchall()
        ]

    return UsageReport(
        since=since,
        until=until,
        overall=overall,
        by_user=by_user,
        by_model=by_model,
        by_surface=by_surface,
        by_day=by_day,
    )


async def usage_for_user(
    user_id: str, *, since: datetime, until: datetime
) -> UsageTotals:
    """One user's spend inside a window."""

    async with user_db.connect() as db:
        cur = await db.execute(
            f"""
            SELECT {_TOTALS_SELECT} FROM token_usage
             WHERE user_id = ? AND occurred_at >= ? AND occurred_at < ?
            """,
            (user_id, since.isoformat(), until.isoformat()),
        )
        row = await cur.fetchone()
    return _totals_from_row(row, key=user_id)


async def tokens_used_in_period(user_id: str, since: datetime, until: datetime) -> int:
    totals = await usage_for_user(user_id, since=since, until=until)
    return totals.total_tokens


# --- quota -------------------------------------------------------------------


async def quota_state(user_id: str) -> QuotaState:
    """Where a user sits against their plan allowance for the current period.

    A user with no subscription is unmetered — Phase A households are not billed,
    and an unassigned account must never be locked out by accident.
    """

    async with user_db.connect() as db:
        cur = await db.execute(
            """
            SELECT s.plan_id, s.status, s.current_period_start, s.current_period_end,
                   p.name AS plan_name, p.monthly_token_allowance
              FROM subscriptions s
              JOIN subscription_plans p ON p.id = s.plan_id
             WHERE s.user_id = ?
            """,
            (user_id,),
        )
        row = await cur.fetchone()

    if row is None:
        return QuotaState(user_id=user_id, unmetered=True)

    status = SubscriptionStatus(str(row["status"]))
    period_start = datetime.fromisoformat(str(row["current_period_start"]))
    period_end = datetime.fromisoformat(str(row["current_period_end"]))
    allowance = int(row["monthly_token_allowance"])
    used = await tokens_used_in_period(user_id, period_start, period_end)

    blocked = not status.entitles_access
    reason = None if not blocked else f"subscription is {status.value}"
    exhausted = allowance > 0 and used >= allowance
    if exhausted and not blocked:
        blocked = True
        reason = "monthly token allowance exhausted"

    return QuotaState(
        user_id=user_id,
        plan_id=str(row["plan_id"]),
        plan_name=str(row["plan_name"]),
        allowance=allowance,
        used=used,
        remaining=None if allowance == 0 else max(0, allowance - used),
        period_start=period_start,
        period_end=period_end,
        exhausted=exhausted,
        unmetered=allowance == 0,
        access_blocked=blocked,
        block_reason=reason,
    )


def default_report_window(days: int = 30) -> tuple[datetime, datetime]:
    """Convenience window for the console's default view."""

    until = datetime.now(UTC)
    return until - timedelta(days=days), until
