"""Subscription plans and per-user subscriptions.

Phase A has no payment processor and does not want one — this is the entitlement
record an operator maintains by hand: which plan a household is on, what token
allowance that carries, how many children it covers, and which model profile it
routes to. When Stripe eventually lands it becomes the local projection of the
billing system rather than the source of truth.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from edututor_api.models.domain.administration import (
    BillingPeriod,
    Subscription,
    SubscriptionPlan,
    SubscriptionPlanWrite,
    SubscriptionStatus,
    SubscriptionWrite,
)
from edututor_api.storage import user_db

_PERIOD_DAYS = {
    BillingPeriod.MONTHLY: 30,
    BillingPeriod.ANNUAL: 365,
    BillingPeriod.NONE: 3650,
}


def _now() -> datetime:
    return datetime.now(UTC)


def _row_to_plan(row: Any) -> SubscriptionPlan:
    return SubscriptionPlan(
        id=str(row["id"]),
        name=str(row["name"]),
        description=str(row["description"]),
        price_cents=int(row["price_cents"]),
        currency=str(row["currency"]),
        billing_period=BillingPeriod(str(row["billing_period"])),
        monthly_token_allowance=int(row["monthly_token_allowance"]),
        max_children=int(row["max_children"]),
        model_profile_id=str(row["model_profile_id"]) if row["model_profile_id"] else None,
        features=_features(str(row["features"])),
        is_active=bool(row["is_active"]),
        is_default=bool(row["is_default"]),
        created_at=datetime.fromisoformat(str(row["created_at"])),
        updated_at=datetime.fromisoformat(str(row["updated_at"])),
    )


def _features(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []
    return [str(item) for item in parsed] if isinstance(parsed, list) else []


def _row_to_subscription(row: Any) -> Subscription:
    return Subscription(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        plan_id=str(row["plan_id"]),
        status=SubscriptionStatus(str(row["status"])),
        current_period_start=datetime.fromisoformat(str(row["current_period_start"])),
        current_period_end=datetime.fromisoformat(str(row["current_period_end"])),
        cancel_at_period_end=bool(row["cancel_at_period_end"]),
        notes=str(row["notes"]),
        created_at=datetime.fromisoformat(str(row["created_at"])),
        updated_at=datetime.fromisoformat(str(row["updated_at"])),
    )


# --- plans -------------------------------------------------------------------


async def list_plans(*, include_inactive: bool = True) -> list[SubscriptionPlan]:
    query = "SELECT * FROM subscription_plans"
    if not include_inactive:
        query += " WHERE is_active = 1"
    query += " ORDER BY price_cents, name COLLATE NOCASE"
    async with user_db.connect() as db:
        cur = await db.execute(query)
        rows = await cur.fetchall()
    return [_row_to_plan(row) for row in rows]


async def get_plan(plan_id: str) -> SubscriptionPlan | None:
    async with user_db.connect() as db:
        cur = await db.execute("SELECT * FROM subscription_plans WHERE id = ?", (plan_id,))
        row = await cur.fetchone()
    return _row_to_plan(row) if row is not None else None


async def create_plan(data: SubscriptionPlanWrite) -> SubscriptionPlan:
    now = _now()
    plan_id = f"plan_{uuid4().hex[:12]}"
    async with user_db.connect() as db:
        if data.is_default:
            await db.execute("UPDATE subscription_plans SET is_default = 0")
        await db.execute(
            """
            INSERT INTO subscription_plans (
                id, name, description, price_cents, currency, billing_period,
                monthly_token_allowance, max_children, model_profile_id, features,
                is_active, is_default, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                plan_id,
                data.name,
                data.description,
                data.price_cents,
                data.currency.upper(),
                data.billing_period.value,
                data.monthly_token_allowance,
                data.max_children,
                data.model_profile_id,
                json.dumps(data.features),
                int(data.is_active),
                int(data.is_default),
                now.isoformat(),
                now.isoformat(),
            ),
        )
        await db.commit()
    created = await get_plan(plan_id)
    assert created is not None
    return created


async def update_plan(plan_id: str, data: SubscriptionPlanWrite) -> SubscriptionPlan:
    if await get_plan(plan_id) is None:
        raise LookupError("plan not found")
    async with user_db.connect() as db:
        if data.is_default:
            await db.execute("UPDATE subscription_plans SET is_default = 0")
        await db.execute(
            """
            UPDATE subscription_plans
               SET name = ?, description = ?, price_cents = ?, currency = ?,
                   billing_period = ?, monthly_token_allowance = ?, max_children = ?,
                   model_profile_id = ?, features = ?, is_active = ?, is_default = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (
                data.name,
                data.description,
                data.price_cents,
                data.currency.upper(),
                data.billing_period.value,
                data.monthly_token_allowance,
                data.max_children,
                data.model_profile_id,
                json.dumps(data.features),
                int(data.is_active),
                int(data.is_default),
                _now().isoformat(),
                plan_id,
            ),
        )
        await db.commit()
    updated = await get_plan(plan_id)
    assert updated is not None
    return updated


async def delete_plan(plan_id: str) -> None:
    """Delete a plan. Refuses while any subscription still points at it."""

    async with user_db.connect() as db:
        cur = await db.execute(
            "SELECT COUNT(*) AS n FROM subscriptions WHERE plan_id = ?", (plan_id,)
        )
        row = await cur.fetchone()
        if row is not None and int(row["n"]) > 0:
            raise ValueError(
                f"{row['n']} subscription(s) still on this plan — move them first"
            )
        cur = await db.execute("DELETE FROM subscription_plans WHERE id = ?", (plan_id,))
        if cur.rowcount == 0:
            raise LookupError("plan not found")
        await db.commit()


# --- subscriptions -----------------------------------------------------------


async def get_subscription(user_id: str) -> Subscription | None:
    async with user_db.connect() as db:
        cur = await db.execute("SELECT * FROM subscriptions WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
    return _row_to_subscription(row) if row is not None else None


async def list_subscriptions() -> list[Subscription]:
    async with user_db.connect() as db:
        cur = await db.execute("SELECT * FROM subscriptions ORDER BY updated_at DESC")
        rows = await cur.fetchall()
    return [_row_to_subscription(row) for row in rows]


async def set_subscription(user_id: str, data: SubscriptionWrite) -> Subscription:
    """Assign or change a user's subscription.

    Changing the plan restarts the billing period, so allowance accounting lines
    up with the plan the user is actually on.
    """

    plan = await get_plan(data.plan_id)
    if plan is None:
        raise LookupError("plan not found")

    existing = await get_subscription(user_id)
    now = _now()
    days = data.period_days or _PERIOD_DAYS[plan.billing_period]

    if existing is not None and existing.plan_id == data.plan_id and data.period_days is None:
        period_start, period_end = existing.current_period_start, existing.current_period_end
    else:
        period_start, period_end = now, now + timedelta(days=days)

    subscription_id = existing.id if existing else f"sub_{uuid4().hex[:12]}"
    created_at = existing.created_at if existing else now

    async with user_db.connect() as db:
        await db.execute(
            """
            INSERT INTO subscriptions (
                id, user_id, plan_id, status, current_period_start, current_period_end,
                cancel_at_period_end, notes, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(user_id) DO UPDATE
                SET plan_id = excluded.plan_id,
                    status = excluded.status,
                    current_period_start = excluded.current_period_start,
                    current_period_end = excluded.current_period_end,
                    cancel_at_period_end = excluded.cancel_at_period_end,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
            """,
            (
                subscription_id,
                user_id,
                data.plan_id,
                data.status.value,
                period_start.isoformat(),
                period_end.isoformat(),
                int(data.cancel_at_period_end),
                data.notes,
                created_at.isoformat(),
                now.isoformat(),
            ),
        )
        await db.commit()
    updated = await get_subscription(user_id)
    assert updated is not None
    return updated


async def cancel_subscription(user_id: str, *, immediately: bool = False) -> Subscription:
    """Cancel now, or let the current period run out."""

    existing = await get_subscription(user_id)
    if existing is None:
        raise LookupError("no subscription for that user")
    now = _now()
    async with user_db.connect() as db:
        if immediately:
            await db.execute(
                """UPDATE subscriptions
                      SET status = ?, cancel_at_period_end = 0,
                          current_period_end = ?, updated_at = ?
                    WHERE user_id = ?""",
                (SubscriptionStatus.CANCELLED.value, now.isoformat(), now.isoformat(), user_id),
            )
        else:
            await db.execute(
                """UPDATE subscriptions SET cancel_at_period_end = 1, updated_at = ?
                    WHERE user_id = ?""",
                (now.isoformat(), user_id),
            )
        await db.commit()
    updated = await get_subscription(user_id)
    assert updated is not None
    return updated


async def remove_subscription(user_id: str) -> None:
    """Drop the subscription record entirely (user deleted, or assigned in error)."""

    async with user_db.connect() as db:
        await db.execute("DELETE FROM subscriptions WHERE user_id = ?", (user_id,))
        await db.commit()


async def seed_default_plans() -> None:
    """Create a starter plan set on a fresh install, once.

    The free household plan is the default so pilot accounts land somewhere
    sensible instead of unassigned.
    """

    if await list_plans():
        return
    await create_plan(
        SubscriptionPlanWrite(
            name="Household (pilot)",
            description="Phase-A pilot household. Unmetered while the pilot runs.",
            price_cents=0,
            billing_period=BillingPeriod.NONE,
            monthly_token_allowance=0,
            max_children=2,
            features=["Tutor chat", "Weekly parent digest", "Diagnostics"],
            is_active=True,
            is_default=True,
        )
    )
    await create_plan(
        SubscriptionPlanWrite(
            name="Family",
            description="Two students, metered monthly allowance.",
            price_cents=3900,
            billing_period=BillingPeriod.MONTHLY,
            monthly_token_allowance=2_000_000,
            max_children=2,
            features=["Tutor chat", "Weekly parent digest", "Diagnostics", "Vision marking"],
            is_active=True,
        )
    )
