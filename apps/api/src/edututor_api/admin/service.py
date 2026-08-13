"""Administrative operations over users and households.

Reads return masked contact details; the one function that returns raw PII
(:func:`reveal_contact`) is called from an endpoint that demands a reason and
writes an audit row. Nothing here trusts the caller's role — the router's
``current_admin`` dependency is the gate — but the destructive paths carry their
own guards (an admin cannot delete or demote themselves, and the last remaining
admin cannot be removed) because those mistakes are unrecoverable in a
zero-infrastructure deployment.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from edututor_api.admin.models import (
    AdminOverview,
    AdminUserCreate,
    AdminUserDetail,
    AdminUserSummary,
    AdminUserUpdate,
)
from edututor_api.auth.models import AccountStatus, Role, UserResponse, new_user_id, utcnow
from edututor_api.security.pii import mask_email, mask_name
from edututor_api.storage import user_db

# Long enough that a generated credential is not the weak link, short enough to
# read off a screen once.
_GENERATED_PASSWORD_BYTES = 18


class AdminOperationError(RuntimeError):
    """A guarded administrative action was refused."""


def generate_password() -> str:
    """A strong one-off password for an admin-created account."""

    return secrets.token_urlsafe(_GENERATED_PASSWORD_BYTES)


def _column(row: Any, key: str, default: Any = None) -> Any:
    """Read a column that a mid-migration database may not have yet."""

    try:
        value = row[key]
    except (IndexError, KeyError):
        return default
    return default if value is None else value


def _summary_from_row(row: Any, *, tokens: int = 0) -> AdminUserSummary:
    last_login = str(_column(row, "last_login_at", ""))
    return AdminUserSummary(
        id=str(row["id"]),
        email_masked=mask_email(str(row["email"])),
        name_masked=mask_name(str(row["name"])),
        role=Role(str(row["role"])),
        status=AccountStatus(str(_column(row, "status", "active"))),
        curriculum=str(row["curriculum"]) if row["curriculum"] else None,
        year_level=str(row["year_level"]) if row["year_level"] else None,
        mfa_enabled=bool(_column(row, "mfa_enabled", 0)),
        created_at=datetime.fromisoformat(str(row["created_at"])),
        last_login_at=datetime.fromisoformat(last_login) if last_login else None,
        suspended_reason=str(_column(row, "suspended_reason", "")),
        tokens_last_30d=tokens,
    )


async def list_users(
    *,
    role: str | None = None,
    status: str | None = None,
    query: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[AdminUserSummary]:
    """User list with masked contact details, plan, and recent token spend.

    ``query`` matches against the stored email and name. That means an operator
    searching for a known address still finds the row, while the *response* stays
    masked — searching is not a reveal.
    """

    clauses: list[str] = []
    params: list[Any] = []
    if role:
        clauses.append("u.role = ?")
        params.append(role)
    if status:
        clauses.append("u.status = ?")
        params.append(status)
    if query:
        clauses.append("(u.email LIKE ? OR u.name LIKE ?)")
        needle = f"%{query}%"
        params.extend([needle, needle])
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    since = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    params.extend([since, limit, offset])

    async with user_db.connect() as db:
        cur = await db.execute(
            f"""
            SELECT u.*,
                   p.name AS plan_name,
                   s.status AS subscription_status,
                   (SELECT COUNT(*) FROM child_profiles c WHERE c.parent_id = u.id)
                       AS child_count,
                   (SELECT COALESCE(SUM(t.input_tokens + t.output_tokens), 0)
                      FROM token_usage t
                     WHERE t.user_id = u.id AND t.occurred_at >= ?) AS tokens_30d
              FROM users u
              LEFT JOIN subscriptions s ON s.user_id = u.id
              LEFT JOIN subscription_plans p ON p.id = s.plan_id
              {where}
             ORDER BY u.created_at DESC
             LIMIT ? OFFSET ?
            """,
            params,
        )
        rows = await cur.fetchall()

    summaries = []
    for row in rows:
        summary = _summary_from_row(row, tokens=int(row["tokens_30d"] or 0))
        summary.plan_name = str(row["plan_name"]) if row["plan_name"] else None
        summary.subscription_status = (
            str(row["subscription_status"]) if row["subscription_status"] else None
        )
        summary.child_count = int(row["child_count"] or 0)
        summaries.append(summary)
    return summaries


async def count_users() -> dict[str, int]:
    """Role and status tallies for the overview card."""

    async with user_db.connect() as db:
        cur = await db.execute("SELECT role, status, mfa_enabled FROM users")
        rows = list(await cur.fetchall())
    counts = {
        "users_total": len(rows),
        "students": 0,
        "parents": 0,
        "admins": 0,
        "suspended": 0,
        "mfa_enrolled": 0,
    }
    for row in rows:
        role = str(row["role"])
        counts["students"] += int(role == Role.STUDENT.value)
        counts["parents"] += int(role == Role.PARENT.value)
        counts["admins"] += int(role == Role.ADMIN.value)
        counts["suspended"] += int(str(row["status"] or "active") != AccountStatus.ACTIVE.value)
        counts["mfa_enrolled"] += int(bool(row["mfa_enabled"]))
    return counts


async def get_user_detail(user_id: str) -> AdminUserDetail:
    """One user with quota, effective model, and linkage context."""

    from edututor_api.auth.mfa_service import recovery_codes_remaining
    from edututor_api.services.runtime_config import resolve_model_profile
    from edututor_api.services.token_usage import quota_state

    async with user_db.connect() as db:
        cur = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            raise LookupError("user not found")
        since = (datetime.now(UTC) - timedelta(days=30)).isoformat()
        cur = await db.execute(
            """SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS n
                 FROM token_usage WHERE user_id = ? AND occurred_at >= ?""",
            (user_id, since),
        )
        tokens_row = await cur.fetchone()
        cur = await db.execute(
            "SELECT pack_id FROM user_packs WHERE user_id = ?", (user_id,)
        )
        packs = [str(r["pack_id"]) for r in await cur.fetchall()]
        cur = await db.execute(
            "SELECT parent_id FROM child_profiles WHERE linked_user_id = ?", (user_id,)
        )
        parents = [str(r["parent_id"]) for r in await cur.fetchall()]
        cur = await db.execute(
            "SELECT COUNT(*) AS n FROM child_profiles WHERE parent_id = ?", (user_id,)
        )
        children_row = await cur.fetchone()
        cur = await db.execute(
            """SELECT s.status, p.name AS plan_name
                 FROM subscriptions s
                 JOIN subscription_plans p ON p.id = s.plan_id
                WHERE s.user_id = ?""",
            (user_id,),
        )
        sub_row = await cur.fetchone()

    summary = _summary_from_row(row, tokens=int(tokens_row["n"] if tokens_row else 0))
    profile = await resolve_model_profile(user_id)
    quota = await quota_state(user_id)

    detail = AdminUserDetail(
        **summary.model_dump(),
        selected_pack_ids=packs,
        quota=quota.model_dump(mode="json"),
        effective_model_profile=profile.model_dump(mode="json") if profile else None,
        recovery_codes_remaining=await recovery_codes_remaining(user_id),
    )
    detail.linked_parent_ids = parents
    detail.child_count = int(children_row["n"] if children_row else 0)
    if sub_row is not None:
        detail.plan_name = str(sub_row["plan_name"])
        detail.subscription_status = str(sub_row["status"])
    return detail


async def reveal_contact(user_id: str) -> tuple[str, str]:
    """Raw ``(email, name)``. Callers must audit the reveal."""

    async with user_db.connect() as db:
        cur = await db.execute("SELECT email, name FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
    if row is None:
        raise LookupError("user not found")
    return str(row["email"]), str(row["name"])


async def create_user(data: AdminUserCreate) -> tuple[AdminUserSummary, str]:
    """Create an account from the console. Returns the summary and the password.

    Unlike public registration this may mint an admin — the caller is already
    authenticated as one.
    """

    from edututor_api.auth.service import _hash_password

    password = data.password or generate_password()
    now = utcnow()
    user_id = new_user_id()
    async with user_db.connect() as db:
        cur = await db.execute("SELECT 1 FROM users WHERE email = ?", (str(data.email),))
        if await cur.fetchone() is not None:
            raise AdminOperationError("an account with that email already exists")
        await db.execute(
            """
            INSERT INTO users (
                id, email, password_hash, role, name, curriculum, year_level,
                created_at, status, updated_at, last_login_at, suspended_reason, mfa_enabled
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                user_id,
                str(data.email),
                _hash_password(password),
                data.role.value,
                data.name,
                data.curriculum or "ncea",
                data.year_level or "year_11",
                now.isoformat(),
                AccountStatus.ACTIVE.value,
                now.isoformat(),
                "",
                "",
                0,
            ),
        )
        # Adopt any child profile a parent pre-registered against this address.
        await db.execute(
            """UPDATE child_profiles SET linked_user_id = ?, updated_at = ?
                WHERE email = ? AND linked_user_id IS NULL""",
            (user_id, now.isoformat(), str(data.email)),
        )
        await db.commit()

    return (await list_users(query=str(data.email), limit=1))[0], password


async def update_user(actor: UserResponse, user_id: str, data: AdminUserUpdate) -> AdminUserSummary:
    """Patch a user. Guards the two changes an admin cannot undo alone."""

    async with user_db.connect() as db:
        cur = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            raise LookupError("user not found")
        current_role = Role(str(row["role"]))

        if data.role is not None and data.role != current_role:
            if user_id == actor.id:
                raise AdminOperationError(
                    "you cannot change your own role — ask another admin"
                )
            if current_role == Role.ADMIN and await _admin_count(db) <= 1:
                raise AdminOperationError("this is the last admin account")

        if (
            data.status is not None
            and data.status != AccountStatus.ACTIVE
            and user_id == actor.id
        ):
            raise AdminOperationError("you cannot suspend your own account")

        updates: list[str] = []
        params: list[Any] = []
        for column, value in (
            ("name", data.name),
            ("curriculum", data.curriculum),
            ("year_level", data.year_level),
            ("suspended_reason", data.suspended_reason),
        ):
            if value is not None:
                updates.append(f"{column} = ?")
                params.append(value)
        if data.email is not None:
            cur = await db.execute(
                "SELECT 1 FROM users WHERE email = ? AND id != ?", (str(data.email), user_id)
            )
            if await cur.fetchone() is not None:
                raise AdminOperationError("another account already uses that email")
            updates.append("email = ?")
            params.append(str(data.email))
        if data.role is not None:
            updates.append("role = ?")
            params.append(data.role.value)
        if data.status is not None:
            updates.append("status = ?")
            params.append(data.status.value)
            if data.status == AccountStatus.ACTIVE and data.suspended_reason is None:
                updates.append("suspended_reason = ?")
                params.append("")

        if updates:
            updates.append("updated_at = ?")
            params.append(utcnow().isoformat())
            params.append(user_id)
            await db.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)
            await db.commit()

    return await _summary_for(user_id)


async def set_password(user_id: str, new_password: str) -> None:
    """Set a user's password directly and burn any outstanding reset tokens."""

    from edututor_api.auth.service import _hash_password

    async with user_db.connect() as db:
        cur = await db.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (_hash_password(new_password), utcnow().isoformat(), user_id),
        )
        if cur.rowcount == 0:
            raise LookupError("user not found")
        await db.execute(
            """UPDATE password_reset_tokens SET consumed_at = ?
                WHERE user_id = ? AND consumed_at IS NULL""",
            (utcnow().isoformat(), user_id),
        )
        await db.commit()


async def delete_user(actor: UserResponse, user_id: str) -> None:
    """Erase a user and everything attached to them.

    This is the privacy-request path, so it is a real delete rather than a flag:
    profile rows, subscription, MFA enrolment and reset tokens all go. Token
    usage rows are kept for financial reporting but are de-identified — the
    ``user_id`` is nulled, so spend history survives without the person.
    """

    if user_id == actor.id:
        raise AdminOperationError("you cannot delete your own account")

    async with user_db.connect() as db:
        cur = await db.execute("SELECT role FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            raise LookupError("user not found")
        if Role(str(row["role"])) == Role.ADMIN and await _admin_count(db) <= 1:
            raise AdminOperationError("this is the last admin account")

        await db.execute("UPDATE token_usage SET user_id = NULL WHERE user_id = ?", (user_id,))
        await db.execute("DELETE FROM subscriptions WHERE user_id = ?", (user_id,))
        await db.execute("DELETE FROM user_mfa WHERE user_id = ?", (user_id,))
        await db.execute("DELETE FROM user_mfa_recovery WHERE user_id = ?", (user_id,))
        await db.execute("DELETE FROM password_reset_tokens WHERE user_id = ?", (user_id,))
        await db.execute("DELETE FROM user_packs WHERE user_id = ?", (user_id,))
        await db.execute("DELETE FROM user_subjects WHERE user_id = ?", (user_id,))
        await db.execute("DELETE FROM model_assignments WHERE scope = 'user' AND scope_id = ?",
                         (user_id,))
        await db.execute("DELETE FROM child_profiles WHERE parent_id = ?", (user_id,))
        await db.execute(
            "UPDATE child_profiles SET linked_user_id = NULL WHERE linked_user_id = ?",
            (user_id,),
        )
        await db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        await db.commit()


async def _admin_count(db: Any) -> int:
    cur = await db.execute(
        "SELECT COUNT(*) AS n FROM users WHERE role = ? AND status = ?",
        (Role.ADMIN.value, AccountStatus.ACTIVE.value),
    )
    row = await cur.fetchone()
    return int(row["n"]) if row else 0


async def _summary_for(user_id: str) -> AdminUserSummary:
    async with user_db.connect() as db:
        cur = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
    if row is None:
        raise LookupError("user not found")
    return _summary_from_row(row)


async def build_overview(*, grading_mode: str) -> AdminOverview:
    """Counters for the console landing page."""

    import asyncio

    from edututor_api.services.runtime_config import (
        effective_smtp_settings,
        list_model_profiles,
    )
    from edututor_api.services.smtp_health import check_smtp_reachable, smtp_configured
    from edututor_api.services.subscriptions import list_plans
    from edututor_api.services.token_usage import build_usage_report, default_report_window

    counts = await count_users()
    since, until = default_report_window(30)
    report = await build_usage_report(since=since, until=until, limit=1)
    plans = await list_plans()
    profiles = await list_model_profiles()
    smtp_cfg = await effective_smtp_settings()
    # Reachability opens a TCP socket; keep it off the event loop.
    smtp_status = await asyncio.to_thread(check_smtp_reachable, 3.0, smtp_cfg)

    async with user_db.connect() as db:
        cur = await db.execute(
            "SELECT COUNT(*) AS n FROM subscriptions WHERE status IN ('active','trialing')"
        )
        row = await cur.fetchone()
        active_subs = int(row["n"]) if row else 0

    return AdminOverview(
        **counts,
        active_subscriptions=active_subs,
        plans=len(plans),
        model_profiles=len(profiles),
        tokens_last_30d=report.overall.total_tokens,
        cost_last_30d_usd=report.overall.cost_usd,
        smtp_configured=smtp_configured(smtp_cfg),
        smtp_reachable=smtp_status.reachable,
        grading_mode=grading_mode,
    )
