"""MFA enrolment and verification, backed by the shared user database.

Enrolment is two-step on purpose: ``begin_enrolment`` stores an *unconfirmed*
seed, and MFA only switches on once ``confirm_enrolment`` sees a working code.
That stops a user locking themselves out of an account with a mistyped seed.

Seeds are encrypted at rest (``security.crypto``); recovery codes are stored as
argon2 hashes, exactly like passwords, and each may be spent once.

A used TOTP step is recorded, so a code intercepted inside its 30-second window
cannot be replayed against the same account.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any
from uuid import uuid4

from edututor_api.auth.models import Role, UserResponse, utcnow
from edututor_api.security import mfa
from edututor_api.security.crypto import SecretDecryptionError, decrypt_secret, encrypt_secret
from edututor_api.storage import user_db


class MfaError(RuntimeError):
    """Enrolment or verification could not be completed."""


def _hash_code(code: str) -> str:
    from edututor_api.auth.service import _hash_password

    return _hash_password(code)


def _verify_code(code: str, hashed: str) -> bool:
    from edututor_api.auth.service import _verify_password

    return _verify_password(code, hashed)


async def get_mfa_record(user_id: str) -> dict[str, Any] | None:
    """Raw MFA row for a user, or None when never enrolled."""

    async with user_db.connect() as db:
        cur = await db.execute("SELECT * FROM user_mfa WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
    return dict(row) if row is not None else None


async def is_mfa_active(user_id: str) -> bool:
    """True only when enrolment was confirmed — a pending seed does not count."""

    record = await get_mfa_record(user_id)
    return bool(record and record.get("confirmed_at"))


async def mfa_required_for(user: UserResponse) -> bool:
    """Whether policy demands a second factor for this account.

    Admins are covered by ``admin_require_mfa`` (on by default): the admin
    surface stays closed until they enrol.
    """

    from edututor_api.config import settings

    return user.role == Role.ADMIN and settings.admin_require_mfa


async def begin_enrolment(user: UserResponse) -> tuple[str, str, bool]:
    """Create (or replace) an unconfirmed seed.

    Returns ``(secret, provisioning_uri, already_enrolled)``. An account with MFA
    already active is not disturbed — the caller is told to disable it first.
    """

    existing = await get_mfa_record(user.id)
    if existing and existing.get("confirmed_at"):
        return "", "", True

    secret = mfa.generate_secret()
    now = utcnow().isoformat()
    async with user_db.connect() as db:
        await db.execute(
            """
            INSERT INTO user_mfa (user_id, secret_enc, confirmed_at, created_at)
                 VALUES (?, ?, NULL, ?)
            ON CONFLICT(user_id) DO UPDATE
                SET secret_enc = excluded.secret_enc,
                    confirmed_at = NULL,
                    created_at = excluded.created_at,
                    last_used_counter = NULL
            """,
            (user.id, encrypt_secret(secret), now),
        )
        await db.commit()
    return secret, mfa.provisioning_uri(secret, account=str(user.email)), False


async def confirm_enrolment(user: UserResponse, code: str) -> list[str]:
    """Activate MFA once a live code proves the authenticator is paired.

    Returns freshly minted recovery codes — the only time they are readable.
    """

    record = await get_mfa_record(user.id)
    if record is None:
        raise MfaError("start MFA enrolment before confirming it")
    if record.get("confirmed_at"):
        raise MfaError("MFA is already enabled for this account")

    secret = _decrypt_seed(record)
    if not mfa.verify_totp(secret, code):
        raise MfaError("that code did not match — check your authenticator's clock")

    codes = mfa.generate_recovery_codes()
    now = utcnow()
    async with user_db.connect() as db:
        # ``last_used_counter`` is deliberately left unset here. The replay guard
        # belongs on the login path; burning the current time step at enrolment
        # would reject the very next sign-in whenever it lands inside the same
        # 30-second window, which is the common case right after enrolling.
        await db.execute(
            "UPDATE user_mfa SET confirmed_at = ? WHERE user_id = ?",
            (now.isoformat(), user.id),
        )
        await db.execute("DELETE FROM user_mfa_recovery WHERE user_id = ?", (user.id,))
        await db.executemany(
            "INSERT INTO user_mfa_recovery (id, user_id, code_hash, used_at) VALUES (?,?,?,NULL)",
            [
                (f"rec_{uuid4().hex[:12]}", user.id, _hash_code(mfa.normalise_recovery_code(c)))
                for c in codes
            ],
        )
        await db.execute("UPDATE users SET mfa_enabled = 1 WHERE id = ?", (user.id,))
        await db.commit()
    return codes


async def verify_login_code(user_id: str, code: str) -> bool:
    """Check a TOTP code, falling back to a single-use recovery code.

    Rejects a code whose 30-second step was already spent on this account.
    """

    record = await get_mfa_record(user_id)
    if record is None or not record.get("confirmed_at"):
        return False

    candidate = (code or "").strip()
    if candidate.replace(" ", "").isdigit():
        secret = _decrypt_seed(record)
        if not mfa.verify_totp(secret, candidate):
            return False
        counter = _counter_now()
        last = record.get("last_used_counter")
        if last is not None and int(last) >= counter:
            return False  # replay of a code already spent in this window
        await _stamp_use(user_id, counter)
        return True

    return await _consume_recovery_code(user_id, candidate)


async def _consume_recovery_code(user_id: str, candidate: str) -> bool:
    normalised = mfa.normalise_recovery_code(candidate)
    if not normalised:
        return False
    async with user_db.connect() as db:
        cur = await db.execute(
            "SELECT id, code_hash FROM user_mfa_recovery WHERE user_id = ? AND used_at IS NULL",
            (user_id,),
        )
        rows = await cur.fetchall()
        for row in rows:
            if _verify_code(normalised, row["code_hash"]):
                await db.execute(
                    "UPDATE user_mfa_recovery SET used_at = ? WHERE id = ?",
                    (utcnow().isoformat(), row["id"]),
                )
                await db.execute(
                    "UPDATE user_mfa SET last_used_at = ? WHERE user_id = ?",
                    (utcnow().isoformat(), user_id),
                )
                await db.commit()
                return True
    return False


async def disable_mfa(user_id: str) -> None:
    """Remove the second factor and every unused recovery code."""

    async with user_db.connect() as db:
        await db.execute("DELETE FROM user_mfa WHERE user_id = ?", (user_id,))
        await db.execute("DELETE FROM user_mfa_recovery WHERE user_id = ?", (user_id,))
        await db.execute("UPDATE users SET mfa_enabled = 0 WHERE id = ?", (user_id,))
        await db.commit()


async def recovery_codes_remaining(user_id: str) -> int:
    async with user_db.connect() as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM user_mfa_recovery WHERE user_id = ? AND used_at IS NULL",
            (user_id,),
        )
        row = await cur.fetchone()
    return int(row[0]) if row else 0


async def confirmed_at(user_id: str) -> datetime | None:
    record = await get_mfa_record(user_id)
    stamp = record.get("confirmed_at") if record else None
    return datetime.fromisoformat(stamp) if stamp else None


def _counter_now() -> int:
    return int(time.time()) // mfa.TOTP_STEP_SECONDS


def _decrypt_seed(record: dict[str, Any]) -> str:
    try:
        return decrypt_secret(str(record["secret_enc"])) or ""
    except SecretDecryptionError as exc:
        # The encryption key changed under us. Say so plainly rather than
        # failing as "wrong code", which would send the user round in circles.
        raise MfaError(
            "stored MFA seed can no longer be decrypted; an admin must reset MFA "
            "for this account"
        ) from exc


async def _stamp_use(user_id: str, counter: int) -> None:
    async with user_db.connect() as db:
        await db.execute(
            "UPDATE user_mfa SET last_used_at = ?, last_used_counter = ? WHERE user_id = ?",
            (utcnow().isoformat(), counter, user_id),
        )
        await db.commit()
