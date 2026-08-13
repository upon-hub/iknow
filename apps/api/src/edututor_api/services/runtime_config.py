"""Runtime-maintainable configuration: SMTP relay and model profiles.

Everything here is settable by an administrator at runtime and outranks the
environment. The precedence is deliberately one-way:

    database override  >  environment / .env  >  code default

so a deployment keeps booting from ``.env`` alone, and an operator can then
correct SMTP or swap the model in the console without a redeploy.

Secrets (the SMTP password) are encrypted before they touch SQLite and are never
returned by a read API — only a ``*_set`` boolean is exposed.
"""

from __future__ import annotations

import contextlib
import json
from typing import Any
from uuid import uuid4

from edututor_api.config import Settings, settings
from edututor_api.models.domain.administration import (
    ModelProfile,
    ModelProfileWrite,
    Provider,
)
from edututor_api.security.crypto import SecretDecryptionError, decrypt_secret, encrypt_secret
from edututor_api.storage import user_db

# --- runtime settings key/value ---------------------------------------------

SMTP_KEYS = (
    "smtp.host",
    "smtp.port",
    "smtp.tls",
    "smtp.user",
    "smtp.password",
    "smtp.from",
)
_SECRET_KEYS = frozenset({"smtp.password"})


async def get_setting(key: str) -> str | None:
    """Raw stored value (still encrypted for secret keys), or None."""

    async with user_db.connect() as db:
        cur = await db.execute("SELECT value FROM runtime_settings WHERE key = ?", (key,))
        row = await cur.fetchone()
    return str(row["value"]) if row is not None else None


async def set_setting(key: str, value: str | None, *, updated_by: str | None = None) -> None:
    """Store (or clear) one runtime setting, encrypting it when it is a secret."""

    from edututor_api.auth.models import utcnow

    if value is None or value == "":
        async with user_db.connect() as db:
            await db.execute("DELETE FROM runtime_settings WHERE key = ?", (key,))
            await db.commit()
        return

    is_secret = key in _SECRET_KEYS
    stored = encrypt_secret(value) if is_secret else value
    async with user_db.connect() as db:
        await db.execute(
            """
            INSERT INTO runtime_settings (key, value, is_secret, updated_at, updated_by)
                 VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE
                SET value = excluded.value,
                    is_secret = excluded.is_secret,
                    updated_at = excluded.updated_at,
                    updated_by = excluded.updated_by
            """,
            (key, stored, int(is_secret), utcnow().isoformat(), updated_by),
        )
        await db.commit()


async def _all_settings() -> dict[str, str]:
    async with user_db.connect() as db:
        cur = await db.execute("SELECT key, value FROM runtime_settings")
        rows = await cur.fetchall()
    return {str(r["key"]): str(r["value"]) for r in rows}


# --- effective SMTP configuration -------------------------------------------


async def effective_smtp_settings() -> Settings:
    """A ``Settings`` copy with any stored SMTP overrides applied.

    Returned as a ``Settings`` instance so it drops straight into the existing
    ``smtp_health`` helpers, which already accept an overrides object.
    """

    stored = await _all_settings()
    if not any(key in stored for key in SMTP_KEYS):
        return settings

    updates: dict[str, Any] = {}
    if "smtp.host" in stored:
        updates["smtp_host"] = stored["smtp.host"]
    if "smtp.port" in stored:
        with contextlib.suppress(ValueError):
            updates["smtp_port"] = int(stored["smtp.port"])
    if "smtp.tls" in stored:
        updates["smtp_tls"] = stored["smtp.tls"].strip().lower() in {"1", "true", "yes", "on"}
    if "smtp.user" in stored:
        updates["smtp_user"] = stored["smtp.user"]
    if "smtp.from" in stored:
        updates["smtp_from"] = stored["smtp.from"]
    if "smtp.password" in stored:
        # Key rotated: fall back to the environment rather than sending with a
        # password we cannot read. The admin console reports it as unset.
        with contextlib.suppress(SecretDecryptionError):
            updates["smtp_password"] = decrypt_secret(stored["smtp.password"])
    return settings.model_copy(update=updates)


async def smtp_admin_view() -> dict[str, Any]:
    """Credential-free description of the effective SMTP config for the console."""

    effective = await effective_smtp_settings()
    stored = await _all_settings()
    return {
        "host": effective.smtp_host,
        "port": effective.smtp_port,
        "tls": effective.smtp_tls,
        "user": effective.smtp_user,
        "from_address": effective.smtp_from,
        "password_set": bool(effective.smtp_password),
        "overridden_keys": sorted(k for k in stored if k in SMTP_KEYS),
        "source": "database" if any(k in stored for k in SMTP_KEYS) else "environment",
    }


# --- model profiles ----------------------------------------------------------


def _row_to_profile(row: Any) -> ModelProfile:
    from datetime import datetime

    return ModelProfile(
        id=str(row["id"]),
        name=str(row["name"]),
        description=str(row["description"]),
        provider=Provider(str(row["provider"])),
        model_chat=str(row["model_chat"]),
        model_extract=str(row["model_extract"]),
        model_grade=str(row["model_grade"]),
        temperature=float(row["temperature"]),
        max_tokens=int(row["max_tokens"]),
        input_cost_per_mtok=float(row["input_cost_per_mtok"]),
        output_cost_per_mtok=float(row["output_cost_per_mtok"]),
        is_active=bool(row["is_active"]),
        is_default=bool(row["is_default"]),
        created_at=datetime.fromisoformat(str(row["created_at"])),
        updated_at=datetime.fromisoformat(str(row["updated_at"])),
    )


async def list_model_profiles(*, include_inactive: bool = True) -> list[ModelProfile]:
    query = "SELECT * FROM model_profiles"
    if not include_inactive:
        query += " WHERE is_active = 1"
    query += " ORDER BY is_default DESC, name COLLATE NOCASE"
    async with user_db.connect() as db:
        cur = await db.execute(query)
        rows = await cur.fetchall()
    return [_row_to_profile(row) for row in rows]


async def get_model_profile(profile_id: str) -> ModelProfile | None:
    async with user_db.connect() as db:
        cur = await db.execute("SELECT * FROM model_profiles WHERE id = ?", (profile_id,))
        row = await cur.fetchone()
    return _row_to_profile(row) if row is not None else None


async def create_model_profile(data: ModelProfileWrite) -> ModelProfile:
    from edututor_api.auth.models import utcnow

    now = utcnow()
    profile_id = f"mp_{uuid4().hex[:12]}"
    async with user_db.connect() as db:
        if data.is_default:
            await db.execute("UPDATE model_profiles SET is_default = 0")
        await db.execute(
            """
            INSERT INTO model_profiles (
                id, name, description, provider, model_chat, model_extract, model_grade,
                temperature, max_tokens, input_cost_per_mtok, output_cost_per_mtok,
                is_active, is_default, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                profile_id,
                data.name,
                data.description,
                data.provider.value,
                data.model_chat,
                data.model_extract,
                data.model_grade,
                data.temperature,
                data.max_tokens,
                data.input_cost_per_mtok,
                data.output_cost_per_mtok,
                int(data.is_active),
                int(data.is_default),
                now.isoformat(),
                now.isoformat(),
            ),
        )
        await db.commit()
    created = await get_model_profile(profile_id)
    assert created is not None
    return created


async def update_model_profile(profile_id: str, data: ModelProfileWrite) -> ModelProfile:
    from edututor_api.auth.models import utcnow

    existing = await get_model_profile(profile_id)
    if existing is None:
        raise LookupError("model profile not found")
    async with user_db.connect() as db:
        if data.is_default:
            await db.execute("UPDATE model_profiles SET is_default = 0")
        await db.execute(
            """
            UPDATE model_profiles
               SET name = ?, description = ?, provider = ?, model_chat = ?,
                   model_extract = ?, model_grade = ?, temperature = ?, max_tokens = ?,
                   input_cost_per_mtok = ?, output_cost_per_mtok = ?,
                   is_active = ?, is_default = ?, updated_at = ?
             WHERE id = ?
            """,
            (
                data.name,
                data.description,
                data.provider.value,
                data.model_chat,
                data.model_extract,
                data.model_grade,
                data.temperature,
                data.max_tokens,
                data.input_cost_per_mtok,
                data.output_cost_per_mtok,
                int(data.is_active),
                int(data.is_default),
                utcnow().isoformat(),
                profile_id,
            ),
        )
        await db.commit()
    updated = await get_model_profile(profile_id)
    assert updated is not None
    return updated


async def delete_model_profile(profile_id: str) -> None:
    """Remove a profile and any assignment pointing at it."""

    async with user_db.connect() as db:
        cur = await db.execute("DELETE FROM model_profiles WHERE id = ?", (profile_id,))
        if cur.rowcount == 0:
            raise LookupError("model profile not found")
        await db.execute("DELETE FROM model_assignments WHERE profile_id = ?", (profile_id,))
        await db.execute(
            "UPDATE subscription_plans SET model_profile_id = NULL WHERE model_profile_id = ?",
            (profile_id,),
        )
        await db.commit()


# --- assignments -------------------------------------------------------------


async def set_model_assignment(
    scope: str, scope_id: str, profile_id: str | None, *, updated_by: str | None = None
) -> None:
    """Bind (or unbind) a model profile to a scope."""

    from edututor_api.auth.models import utcnow

    async with user_db.connect() as db:
        if profile_id is None:
            await db.execute(
                "DELETE FROM model_assignments WHERE scope = ? AND scope_id = ?",
                (scope, scope_id),
            )
        else:
            await db.execute(
                """
                INSERT INTO model_assignments (scope, scope_id, profile_id, updated_at, updated_by)
                     VALUES (?,?,?,?,?)
                ON CONFLICT(scope, scope_id) DO UPDATE
                    SET profile_id = excluded.profile_id,
                        updated_at = excluded.updated_at,
                        updated_by = excluded.updated_by
                """,
                (scope, scope_id, profile_id, utcnow().isoformat(), updated_by),
            )
        await db.commit()


async def _assignment_profile_id(scope: str, scope_id: str) -> str | None:
    async with user_db.connect() as db:
        cur = await db.execute(
            "SELECT profile_id FROM model_assignments WHERE scope = ? AND scope_id = ?",
            (scope, scope_id),
        )
        row = await cur.fetchone()
    return str(row["profile_id"]) if row is not None else None


async def resolve_model_profile(user_id: str | None) -> ModelProfile | None:
    """Which model profile applies to this user.

    Narrowest wins: a per-user assignment, then their plan's profile, then the
    global assignment, then whichever profile is flagged default. ``None`` means
    "no profile configured" and the caller keeps the environment's models.
    """

    candidates: list[str] = []
    if user_id:
        per_user = await _assignment_profile_id("user", user_id)
        if per_user:
            candidates.append(per_user)
        plan_id = await _plan_id_for_user(user_id)
        if plan_id:
            plan_profile = await _plan_model_profile_id(plan_id)
            if plan_profile:
                candidates.append(plan_profile)
            per_plan = await _assignment_profile_id("plan", plan_id)
            if per_plan:
                candidates.append(per_plan)

    global_profile = await _assignment_profile_id("global", "global")
    if global_profile:
        candidates.append(global_profile)

    for candidate in candidates:
        profile = await get_model_profile(candidate)
        if profile is not None and profile.is_active:
            return profile

    async with user_db.connect() as db:
        cur = await db.execute(
            "SELECT * FROM model_profiles WHERE is_default = 1 AND is_active = 1 LIMIT 1"
        )
        row = await cur.fetchone()
    return _row_to_profile(row) if row is not None else None


async def _plan_id_for_user(user_id: str) -> str | None:
    async with user_db.connect() as db:
        cur = await db.execute(
            "SELECT plan_id FROM subscriptions WHERE user_id = ?", (user_id,)
        )
        row = await cur.fetchone()
    return str(row["plan_id"]) if row is not None else None


async def _plan_model_profile_id(plan_id: str) -> str | None:
    async with user_db.connect() as db:
        cur = await db.execute(
            "SELECT model_profile_id FROM subscription_plans WHERE id = ?", (plan_id,)
        )
        row = await cur.fetchone()
    value = row["model_profile_id"] if row is not None else None
    return str(value) if value else None


async def model_assignment_overview() -> dict[str, Any]:
    """Every assignment, for the console's model page."""

    async with user_db.connect() as db:
        cur = await db.execute("SELECT * FROM model_assignments ORDER BY scope, scope_id")
        rows = await cur.fetchall()
    return {
        "assignments": [
            {
                "scope": str(r["scope"]),
                "scope_id": str(r["scope_id"]),
                "profile_id": str(r["profile_id"]),
                "updated_at": str(r["updated_at"]),
            }
            for r in rows
        ]
    }


# --- seeding -----------------------------------------------------------------


async def seed_default_model_profiles() -> None:
    """Create a starter profile from the environment's models, once.

    Gives a fresh install something to point at, and makes the current
    configuration visible in the console instead of implicit in ``.env``.
    """

    existing = await list_model_profiles()
    if existing:
        return
    await create_model_profile(
        ModelProfileWrite(
            name="Default (from environment)",
            description=(
                "Captured from the running configuration at first start. "
                "Edit or add profiles to route cohorts at different models."
            ),
            provider=_provider_from_settings(),
            model_chat=settings.model_chat,
            model_extract=settings.model_extract,
            model_grade=settings.model_grade,
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
            is_active=True,
            is_default=True,
        )
    )


def _provider_from_settings() -> Provider:
    explicit = (settings.llm_provider or "").strip().lower()
    if explicit in {p.value for p in Provider}:
        return Provider(explicit)
    if settings.openai_api_key:
        return Provider.OPENAI
    if settings.azure_foundry_api_key:
        return Provider.AZURE
    if settings.anthropic_api_key:
        return Provider.ANTHROPIC
    return Provider.OFFLINE


def features_to_json(features: list[str]) -> str:
    return json.dumps(features)


def features_from_json(raw: str) -> list[str]:
    try:
        value = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []
    return [str(item) for item in value] if isinstance(value, list) else []
