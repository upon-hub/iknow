"""Shared handle on the user-side SQLite database.

``auth/service.py`` owns the ``users``/``child_profiles`` tables and created the
file first; everything added for administration (subscriptions, token usage,
runtime settings, MFA, audit) lives in the *same* file so there is one artefact
to back up and so admin queries can join against ``users`` directly.

This module owns the path and the schema for those newer tables. It never
imports ``auth`` at module scope — the dependency runs the other way at import
time — so the auth schema is ensured through a deferred import inside
:func:`ensure_schema`.

Interface is async (aiosqlite) to match the existing store; swapping in asyncpg
for Phase B stays a drop-in.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

_db_path: Path = Path("data") / "users.db"
_init_lock = asyncio.Lock()
_initialised = False


def configure(db_path: Path | str) -> None:
    """Point the admin tables at a database file and force re-initialisation.

    Called by ``auth.service.init_auth`` so a single call configures both halves.
    """

    global _db_path, _initialised
    _db_path = Path(db_path)
    _initialised = False


def db_path() -> Path:
    """Current database path."""

    return _db_path


# --- schema ------------------------------------------------------------------

_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS runtime_settings (
        key         TEXT PRIMARY KEY,
        value       TEXT NOT NULL,
        is_secret   INTEGER NOT NULL DEFAULT 0,
        updated_at  TEXT NOT NULL,
        updated_by  TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS model_profiles (
        id                   TEXT PRIMARY KEY,
        name                 TEXT NOT NULL,
        description          TEXT NOT NULL DEFAULT '',
        provider             TEXT NOT NULL,
        model_chat           TEXT NOT NULL,
        model_extract        TEXT NOT NULL,
        model_grade          TEXT NOT NULL,
        temperature          REAL NOT NULL DEFAULT 0.0,
        max_tokens           INTEGER NOT NULL DEFAULT 1024,
        input_cost_per_mtok  REAL NOT NULL DEFAULT 0.0,
        output_cost_per_mtok REAL NOT NULL DEFAULT 0.0,
        is_active            INTEGER NOT NULL DEFAULT 1,
        is_default           INTEGER NOT NULL DEFAULT 0,
        created_at           TEXT NOT NULL,
        updated_at           TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS model_assignments (
        scope      TEXT NOT NULL CHECK (scope IN ('global','plan','user')),
        scope_id   TEXT NOT NULL,
        profile_id TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        updated_by TEXT,
        PRIMARY KEY (scope, scope_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS subscription_plans (
        id                      TEXT PRIMARY KEY,
        name                    TEXT NOT NULL,
        description             TEXT NOT NULL DEFAULT '',
        price_cents             INTEGER NOT NULL DEFAULT 0,
        currency                TEXT NOT NULL DEFAULT 'NZD',
        billing_period          TEXT NOT NULL DEFAULT 'monthly'
                                CHECK (billing_period IN ('monthly','annual','none')),
        monthly_token_allowance INTEGER NOT NULL DEFAULT 0,
        max_children            INTEGER NOT NULL DEFAULT 1,
        model_profile_id        TEXT,
        features                TEXT NOT NULL DEFAULT '[]',
        is_active               INTEGER NOT NULL DEFAULT 1,
        is_default              INTEGER NOT NULL DEFAULT 0,
        created_at              TEXT NOT NULL,
        updated_at              TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS subscriptions (
        id                   TEXT PRIMARY KEY,
        user_id              TEXT NOT NULL UNIQUE,
        plan_id              TEXT NOT NULL,
        status               TEXT NOT NULL DEFAULT 'active'
                             CHECK (status IN
                                 ('trialing','active','past_due','paused','cancelled')),
        current_period_start TEXT NOT NULL,
        current_period_end   TEXT NOT NULL,
        cancel_at_period_end INTEGER NOT NULL DEFAULT 0,
        notes                TEXT NOT NULL DEFAULT '',
        created_at           TEXT NOT NULL,
        updated_at           TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(plan_id) REFERENCES subscription_plans(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS token_usage (
        id            TEXT PRIMARY KEY,
        user_id       TEXT,
        occurred_at   TEXT NOT NULL,
        provider      TEXT NOT NULL,
        model         TEXT NOT NULL,
        surface       TEXT NOT NULL DEFAULT 'text',
        operation     TEXT NOT NULL DEFAULT 'chat',
        pack_id       TEXT,
        input_tokens  INTEGER NOT NULL DEFAULT 0,
        output_tokens INTEGER NOT NULL DEFAULT 0,
        credits       REAL NOT NULL DEFAULT 0,
        cost_usd      REAL NOT NULL DEFAULT 0,
        estimated     INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS admin_audit_log (
        id           TEXT PRIMARY KEY,
        occurred_at  TEXT NOT NULL,
        actor_id     TEXT,
        actor_label  TEXT NOT NULL DEFAULT '',
        action       TEXT NOT NULL,
        target_type  TEXT NOT NULL DEFAULT '',
        target_id    TEXT NOT NULL DEFAULT '',
        target_label TEXT NOT NULL DEFAULT '',
        detail       TEXT NOT NULL DEFAULT '{}',
        client_hash  TEXT NOT NULL DEFAULT '',
        success      INTEGER NOT NULL DEFAULT 1
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_mfa (
        user_id           TEXT PRIMARY KEY,
        secret_enc        TEXT NOT NULL,
        confirmed_at      TEXT,
        created_at        TEXT NOT NULL,
        last_used_at      TEXT,
        last_used_counter INTEGER,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_mfa_recovery (
        id        TEXT PRIMARY KEY,
        user_id   TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        used_at   TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_usage_user_time ON token_usage(user_id, occurred_at)",
    "CREATE INDEX IF NOT EXISTS idx_usage_time ON token_usage(occurred_at)",
    "CREATE INDEX IF NOT EXISTS idx_usage_model ON token_usage(model)",
    "CREATE INDEX IF NOT EXISTS idx_audit_time ON admin_audit_log(occurred_at)",
    "CREATE INDEX IF NOT EXISTS idx_audit_actor ON admin_audit_log(actor_id)",
    "CREATE INDEX IF NOT EXISTS idx_mfa_recovery_user ON user_mfa_recovery(user_id)",
)

# Columns added to the pre-existing ``users`` table for administration.
_USER_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("status", "TEXT", "'active'"),
    ("updated_at", "TEXT", "''"),
    ("last_login_at", "TEXT", "''"),
    ("suspended_reason", "TEXT", "''"),
    ("mfa_enabled", "INTEGER", "0"),
)


async def migrate_users_table(db: aiosqlite.Connection) -> None:
    """Widen the ``users`` table for administration.

    Two changes: the ``role`` CHECK constraint has to admit ``'admin'``, and a
    handful of lifecycle columns are added. SQLite cannot alter a CHECK in place,
    so a database created before this change is rebuilt through the standard
    copy-and-rename dance. Fresh databases are already correct (see
    ``auth/service.py``) and skip the rebuild entirely.
    """

    cur = await db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'")
    row = await cur.fetchone()
    table_sql = str(row[0]) if row and row[0] else ""

    if table_sql and "'admin'" not in table_sql:
        await db.execute("PRAGMA foreign_keys=OFF")
        await db.execute(
            """
            CREATE TABLE users_migrated (
                id            TEXT PRIMARY KEY,
                email         TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role          TEXT NOT NULL CHECK (role IN ('parent','student','admin')),
                name          TEXT NOT NULL,
                curriculum    TEXT NOT NULL DEFAULT 'ncea',
                year_level    TEXT NOT NULL DEFAULT 'year_11',
                created_at    TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            INSERT INTO users_migrated
                (id, email, password_hash, role, name, curriculum, year_level, created_at)
            SELECT id, email, password_hash, role, name, curriculum, year_level, created_at
              FROM users
            """
        )
        await db.execute("DROP TABLE users")
        await db.execute("ALTER TABLE users_migrated RENAME TO users")
        await db.execute("PRAGMA foreign_keys=ON")

    for column, sql_type, default in _USER_COLUMNS:
        try:
            await db.execute(
                f"ALTER TABLE users ADD COLUMN {column} {sql_type} NOT NULL DEFAULT {default}"
            )
        except aiosqlite.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise


async def ensure_schema() -> None:
    """Create the administration tables if absent (idempotent).

    Ensures the auth schema first, since these tables reference ``users``.
    """

    global _initialised
    if _initialised:
        return
    async with _init_lock:
        if _initialised:
            return
        # Deferred import: auth.service imports this module at module scope, so
        # the reverse edge has to be resolved lazily. The auth schema (which owns
        # ``users``) must exist before these tables reference it.
        from edututor_api.auth.service import _ensure_schema as ensure_auth_schema

        await ensure_auth_schema()

        _db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(_db_path) as db:
            for statement in _SCHEMA:
                await db.execute(statement)
            await db.commit()
        _initialised = True


@asynccontextmanager
async def connect() -> AsyncIterator[aiosqlite.Connection]:
    """Open a connection with the schema ensured and ``Row`` access enabled."""

    await ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        yield db
