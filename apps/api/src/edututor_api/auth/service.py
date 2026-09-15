"""Auth service: SQLite user storage, argon2 hashing, signed session tokens.

The SQLite file lives under the app's data dir (same place as events.jsonl).
Tables are created lazily on first use, so no separate migration step is
needed for S1. The interface is async (aiosqlite) so swapping in asyncpg +
Postgres later (S1 target) is a drop-in.
"""

from __future__ import annotations

import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import aiosqlite
from jose import JWTError, jwt
from passlib.context import CryptContext

from edututor_api.auth.models import (
    ChangePasswordBody,
    ChildProfileCreate,
    ChildProfileResponse,
    ChildProfileUpdate,
    CreateChildAccountBody,
    LinkRequestResponse,
    PasswordResetResponse,
    ProfilesResponse,
    Role,
    StudentProfileSetup,
    UserCreate,
    UserResponse,
    _valid_year_for_curriculum,
    new_child_id,
    new_reset_token_id,
    new_user_id,
    utcnow,
)

# ---- config -----------------------------------------------------------------

_DEFAULT_SECRET = "dev-only-secret-change-me"
JWT_ALG = "HS256"
SESSION_TTL = timedelta(days=7)
RESET_TTL = timedelta(hours=24)

_pwd = CryptContext(schemes=["argon2"], deprecated="auto")

# ---- singletons (initialised by init_auth) ---------------------------------

_secret: str = _DEFAULT_SECRET
_db_path: Path = Path("data") / "users.db"
_init_lock = asyncio.Lock()
_initialised = False


def init_auth(*, db_path: Path | str | None = None, secret: str | None = None) -> None:
    """Configure the auth singletons. Safe to call repeatedly; tests use this
    to point the DB at a temp file."""

    global _secret, _db_path, _initialised
    if db_path is not None:
        _db_path = Path(db_path)
    if secret is not None:
        _secret = secret
    _initialised = False  # force re-init on next DB touch


async def _ensure_schema() -> None:
    """Create the auth tables if they don't exist (idempotent)."""

    global _initialised
    if _initialised:
        return
    async with _init_lock:
        if _initialised:
            return
        _db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(_db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id            TEXT PRIMARY KEY,
                    email         TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role          TEXT NOT NULL CHECK (role IN ('parent','student')),
                    name          TEXT NOT NULL,
                    curriculum    TEXT NOT NULL DEFAULT 'ncea',
                    year_level    TEXT NOT NULL DEFAULT 'year_11',
                    created_at    TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS user_subjects (
                    user_id     TEXT NOT NULL,
                    subject     TEXT NOT NULL,
                    PRIMARY KEY (user_id, subject)
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS user_packs (
                    user_id     TEXT NOT NULL,
                    pack_id     TEXT NOT NULL,
                    PRIMARY KEY (user_id, pack_id)
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS child_profiles (
                    id               TEXT PRIMARY KEY,
                    parent_id        TEXT NOT NULL,
                    name             TEXT NOT NULL,
                    email            TEXT,
                    curriculum       TEXT NOT NULL DEFAULT '',
                    level            TEXT NOT NULL DEFAULT '',
                    subject_focus    TEXT NOT NULL DEFAULT '',
                    notes            TEXT NOT NULL DEFAULT '',
                    linked_user_id   TEXT,
                    created_at       TEXT NOT NULL,
                    updated_at       TEXT NOT NULL,
                    FOREIGN KEY(parent_id) REFERENCES users(id)
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS parent_links (
                    parent_id   TEXT NOT NULL,
                    student_id  TEXT NOT NULL,
                    created_at  TEXT NOT NULL,
                    PRIMARY KEY (parent_id, student_id)
                )
                """
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_child_profiles_parent ON child_profiles(parent_id)"
            )
            await db.execute(
                """CREATE UNIQUE INDEX IF NOT EXISTS idx_child_profiles_email
                ON child_profiles(email)"""
            )
            await db.execute(
                """CREATE UNIQUE INDEX IF NOT EXISTS idx_child_profiles_linked_user
                ON child_profiles(linked_user_id)"""
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    id            TEXT PRIMARY KEY,
                    user_id       TEXT NOT NULL,
                    token_hash    TEXT NOT NULL,
                    created_at    TEXT NOT NULL,
                    expires_at    TEXT NOT NULL,
                    consumed_at   TEXT,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS link_requests (
                    id           TEXT PRIMARY KEY,
                    parent_id    TEXT NOT NULL,
                    student_id   TEXT NOT NULL,
                    status       TEXT NOT NULL DEFAULT 'pending'
                                 CHECK (status IN ('pending','approved','rejected')),
                    created_at   TEXT NOT NULL,
                    responded_at TEXT,
                    FOREIGN KEY(parent_id)  REFERENCES users(id),
                    FOREIGN KEY(student_id) REFERENCES users(id)
                )
                """
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_link_requests_student ON link_requests(student_id)"
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_reset_user ON password_reset_tokens(user_id)"
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_reset_expiry ON password_reset_tokens(expires_at)"
            )
            # Migrate pre-onboarding DBs that are missing profile columns.
            for column, sql_type, default in (
                ("curriculum", "TEXT", "'ncea'"),
                ("year_level", "TEXT", "'year_11'"),
                ("active_pack_id", "TEXT", "''"),
                ("active_concept_id", "TEXT", "''"),
            ):
                try:
                    await db.execute(
                        f"ALTER TABLE users ADD COLUMN {column} {sql_type} "
                        f"NOT NULL DEFAULT {default}"
                    )
                except aiosqlite.OperationalError as exc:
                    if "duplicate column" in str(exc).lower():
                        pass
                    else:
                        raise
            await db.commit()
        _initialised = True


def _hash_password(password: str) -> str:
    return str(_pwd.hash(password))


def _verify_password(password: str, hashed: str) -> bool:
    return bool(_pwd.verify(password, hashed))


def _child_row_to_response(row: aiosqlite.Row) -> ChildProfileResponse:
    return ChildProfileResponse(
        id=row["id"],
        parent_id=row["parent_id"],
        name=row["name"],
        email=row["email"],
        curriculum=row["curriculum"],
        level=row["level"],
        subject_focus=row["subject_focus"],
        notes=row["notes"],
        linked_user_id=row["linked_user_id"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


# ---- token (JWT) helpers ----------------------------------------------------

def create_session_token(user: UserResponse) -> str:
    """Sign a JWT carrying the user id + role. Expires in SESSION_TTL."""

    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": user.id,
        "email": user.email,
        "role": user.role.value,
        "name": user.name,
        "curriculum": user.curriculum,
        "year_level": user.year_level,
        "iat": int(now.timestamp()),
        "exp": int((now + SESSION_TTL).timestamp()),
    }
    return str(jwt.encode(payload, _secret, algorithm=JWT_ALG))


def verify_session_token(token: str) -> dict[str, Any] | None:
    """Return the decoded claims if the token is valid, else None."""

    try:
        claims: dict[str, Any] = jwt.decode(token, _secret, algorithms=[JWT_ALG])
        return claims
    except JWTError:
        return None


# ---- CRUD -------------------------------------------------------------------

async def register_user(data: UserCreate) -> UserResponse:
    """Create a new user. Raises ValueError on duplicate email or mismatched path/year."""

    await _ensure_schema()
    if data.role == Role.STUDENT:
        cur = data.curriculum.value if data.curriculum else None
        yr = data.year_level.value if data.year_level else None
        if cur and yr and not _valid_year_for_curriculum(cur, yr):
            raise ValueError(
                f"{cur.upper()} is not offered for {yr.replace('_', ' ').title()}"
            )
    user = UserResponse(
        id=new_user_id(),
        email=data.email,
        role=data.role,
        name=data.name,
        curriculum=data.curriculum.value if data.role == Role.STUDENT else None,
        year_level=data.year_level.value if data.role == Role.STUDENT else None,
        created_at=utcnow(),
    )
    async with aiosqlite.connect(_db_path) as db:
        try:
            await db.execute(
                """
                INSERT INTO users (
                    id, email, password_hash, role, name, curriculum, year_level, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user.id,
                    user.email,
                    _hash_password(data.password),
                    user.role.value,
                    user.name,
                    user.curriculum or "ncea",
                    user.year_level or "year_11",
                    user.created_at.isoformat(),
                ),
            )
            await db.execute(
                """
                UPDATE child_profiles
                   SET linked_user_id = ?, updated_at = ?
                 WHERE email = ?
                   AND linked_user_id IS NULL
                """,
                (user.id, utcnow().isoformat(), user.email),
            )
            await db.commit()
        except aiosqlite.IntegrityError as exc:
            raise ValueError(f"email already registered: {data.email}") from exc

    # Best-effort welcome email via the configured SMTP relay. Email failure
    # must not block registration (mirrors the password-reset fallback).
    from edututor_api.services.email import send_email
    from edututor_api.services.smtp_health import smtp_configured

    if smtp_configured():
        try:
            await send_email(
                to_addr=user.email,
                subject="Welcome to iKnow",
                text_body=(
                    f"Hi {user.name},\n\n"
                    f"Your iKnow account has been created.\n\n"
                    f"Sign in and pick your first course to get started. "
                    f"If you have any questions, just reply to this email.\n"
                ),
            )
        except Exception:  # noqa: BLE001 — email failure must not block registration
            pass

    return user


async def _row_to_user_response(row: aiosqlite.Row) -> UserResponse:
    return UserResponse(
        id=row["id"],
        email=row["email"],
        role=Role(row["role"]),
        name=row["name"],
        curriculum=row["curriculum"],
        year_level=row["year_level"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


async def authenticate_user(email: str, password: str) -> UserResponse | None:
    """Verify credentials; return the user on success, None on failure."""

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE email = ?", (email,))
        row = await cur.fetchone()

    if row is None:
        # Run a dummy verify to keep timing roughly constant (mitigate timing
        # attacks). The cost is negligible at this scale.
        _verify_password(password, _hash_password("dummy"))
        return None

    if not _verify_password(password, row["password_hash"]):
        return None

    return await _row_to_user_response(row)


async def get_user_by_id(user_id: str) -> UserResponse | None:
    """Look up a user by id (used by the session dependency)."""

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()

    if row is None:
        return None
    return await _row_to_user_response(row)


async def get_user_by_email(email: str) -> UserResponse | None:
    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE email = ?", (email,))
        row = await cur.fetchone()
    if row is None:
        return None
    return await _row_to_user_response(row)


async def get_student_profile(user: UserResponse) -> dict[str, Any]:
    """Return the student's chosen curriculum, year level, subjects, and packs."""

    await _ensure_schema()
    selected_subjects: list[str] = []
    selected_packs: list[str] = []
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT subject FROM user_subjects WHERE user_id = ?", (user.id,))
        selected_subjects = [row["subject"] for row in await cur.fetchall()]
        cur = await db.execute("SELECT pack_id FROM user_packs WHERE user_id = ?", (user.id,))
        selected_packs = [row["pack_id"] for row in await cur.fetchall()]
    return {
        "curriculum": user.curriculum,
        "year_level": user.year_level,
        "selected_subjects": selected_subjects,
        "selected_pack_ids": selected_packs,
    }


async def update_student_profile(
    user: UserResponse,
    data: StudentProfileSetup,
) -> dict[str, Any]:
    """Persist the student's default curriculum/year and chosen courses.

    Mixed-path / mixed-year profiles are allowed. `curriculum` and `year_level`
    only update when explicitly supplied, so callers can change packs without
    touching defaults. Subjects are inferred from the selected packs but can
    also be supplied explicitly.
    """

    await _ensure_schema()

    # Optional defaults: only overwrite when caller explicitly supplies them.
    curriculum = data.curriculum.value if data.curriculum else None
    year_level = data.year_level.value if data.year_level else None
    if (
        curriculum
        and year_level
        and user.role == Role.STUDENT
        and not _valid_year_for_curriculum(curriculum, year_level)
    ):
        raise ValueError(
            f"{curriculum.upper()} is not offered for {year_level.replace('_', ' ').title()}"
        )

    selected_subjects = list(dict.fromkeys(data.selected_subjects))[:20]
    selected_packs = list(dict.fromkeys(data.selected_pack_ids))[:20]

    async with aiosqlite.connect(_db_path) as db:
        if curriculum is not None or year_level is not None or data.name is not None:
            updates = []
            params: list[Any] = []
            if data.name is not None:
                updates.append("name = ?")
                params.append(data.name)
            if curriculum is not None:
                updates.append("curriculum = ?")
                params.append(curriculum)
            if year_level is not None:
                updates.append("year_level = ?")
                params.append(year_level)
            params.append(user.id)
            await db.execute(
                f"UPDATE users SET {', '.join(updates)} WHERE id = ?",
                params,
            )
        await db.execute("DELETE FROM user_subjects WHERE user_id = ?", (user.id,))
        await db.executemany(
            "INSERT INTO user_subjects (user_id, subject) VALUES (?, ?)",
            [(user.id, s) for s in selected_subjects],
        )
        await db.execute("DELETE FROM user_packs WHERE user_id = ?", (user.id,))
        await db.executemany(
            "INSERT INTO user_packs (user_id, pack_id) VALUES (?, ?)",
            [(user.id, p) for p in selected_packs],
        )
        await db.commit()

    # Refresh the in-memory claim with whatever was persisted.
    update: dict[str, Any] = {}
    if data.name is not None:
        update["name"] = data.name
    if curriculum is not None:
        update["curriculum"] = curriculum
    if year_level is not None:
        update["year_level"] = year_level
    updated_user = user.model_copy(update=update)
    return {
        "curriculum": updated_user.curriculum,
        "year_level": updated_user.year_level,
        "selected_subjects": selected_subjects,
        "selected_pack_ids": selected_packs,
    }


async def get_active_course(user: UserResponse) -> dict[str, str | None]:
    """Return the pack/concept the student currently has open, if any.

    Server-persisted (not localStorage) so any browser/device the account signs
    into resumes into the same course.
    """

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT active_pack_id, active_concept_id FROM users WHERE id = ?",
            (user.id,),
        )
        row = await cur.fetchone()
    if row is None:
        return {"pack_id": None, "concept_id": None}
    return {
        "pack_id": row["active_pack_id"] or None,
        "concept_id": row["active_concept_id"] or None,
    }


async def set_active_course(
    user: UserResponse, pack_id: str | None, concept_id: str | None
) -> dict[str, str | None]:
    """Record (or clear, when both are None) the student's currently-open course."""

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        await db.execute(
            "UPDATE users SET active_pack_id = ?, active_concept_id = ? WHERE id = ?",
            (pack_id or "", concept_id or "", user.id),
        )
        await db.commit()
    return {"pack_id": pack_id, "concept_id": concept_id}


async def create_child_profile(
    parent: UserResponse, data: ChildProfileCreate
) -> ChildProfileResponse:
    """Create a child profile owned by a parent."""

    if parent.role != Role.PARENT:
        raise PermissionError("parents only")
    await _ensure_schema()
    now = utcnow()
    linked_user_id: str | None = None
    if data.email is not None:
        existing = await get_user_by_email(data.email)
        if existing is not None:
            linked_user_id = existing.id
    child = ChildProfileResponse(
        id=new_child_id(),
        parent_id=parent.id,
        name=data.name,
        email=data.email,
        curriculum=data.curriculum,
        level=data.level,
        subject_focus=data.subject_focus,
        notes=data.notes,
        linked_user_id=linked_user_id,
        created_at=now,
        updated_at=now,
    )
    async with aiosqlite.connect(_db_path) as db:
        try:
            await db.execute(
                """
                INSERT INTO child_profiles (
                    id, parent_id, name, email, curriculum, level,
                    subject_focus, notes, linked_user_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    child.id,
                    child.parent_id,
                    child.name,
                    child.email,
                    child.curriculum,
                    child.level,
                    child.subject_focus,
                    child.notes,
                    child.linked_user_id,
                    child.created_at.isoformat(),
                    child.updated_at.isoformat(),
                ),
            )
            await db.commit()
        except aiosqlite.IntegrityError as exc:
            raise ValueError("child profile already exists for that email") from exc
    return child


async def update_child_profile(
    parent: UserResponse, child_id: str, data: ChildProfileUpdate
) -> ChildProfileResponse:
    """Patch a child profile owned by the current parent."""

    if parent.role != Role.PARENT:
        raise PermissionError("parents only")
    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM child_profiles WHERE id = ? AND parent_id = ?",
            (child_id, parent.id),
        )
        row = await cur.fetchone()
        if row is None:
            raise LookupError("child profile not found")
        existing = _child_row_to_response(row)
        updated = ChildProfileResponse(
            id=existing.id,
            parent_id=existing.parent_id,
            name=data.name or existing.name,
            email=data.email if data.email is not None else existing.email,
            curriculum=data.curriculum if data.curriculum is not None else existing.curriculum,
            level=data.level if data.level is not None else existing.level,
            subject_focus=(
                data.subject_focus if data.subject_focus is not None else existing.subject_focus
            ),
            notes=data.notes if data.notes is not None else existing.notes,
            linked_user_id=existing.linked_user_id,
            created_at=existing.created_at,
            updated_at=utcnow(),
        )
        try:
            await db.execute(
                """
                UPDATE child_profiles
                   SET name = ?, email = ?, curriculum = ?, level = ?,
                       subject_focus = ?, notes = ?, updated_at = ?
                 WHERE id = ? AND parent_id = ?
                """,
                (
                    updated.name,
                    updated.email,
                    updated.curriculum,
                    updated.level,
                    updated.subject_focus,
                    updated.notes,
                    updated.updated_at.isoformat(),
                    child_id,
                    parent.id,
                ),
            )
            if updated.email and updated.linked_user_id is None:
                cur = await db.execute(
                    "SELECT id FROM users WHERE email = ?",
                    (updated.email,),
                )
                linked = await cur.fetchone()
                if linked is not None:
                    await db.execute(
                        """
                        UPDATE child_profiles
                           SET linked_user_id = ?, updated_at = ?
                         WHERE id = ? AND parent_id = ?
                        """,
                        (linked[0], utcnow().isoformat(), child_id, parent.id),
                    )
                    updated = updated.model_copy(
                        update={"linked_user_id": linked[0], "updated_at": utcnow()}
                    )
            await db.commit()
        except aiosqlite.IntegrityError as exc:
            raise ValueError("child profile update failed") from exc
    return updated


async def list_child_profiles_for_user(user: UserResponse) -> list[ChildProfileResponse]:
    """Return parent-owned child profiles, or linked profiles for a student."""

    await _ensure_schema()
    query = (
        "SELECT * FROM child_profiles WHERE parent_id = ? ORDER BY created_at DESC"
        if user.role == Role.PARENT
        else "SELECT * FROM child_profiles WHERE linked_user_id = ? ORDER BY created_at DESC"
    )
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(query, (user.id,))
        rows = await cur.fetchall()
    return [_child_row_to_response(row) for row in rows]


async def get_child_profile_by_id(child_id: str) -> ChildProfileResponse | None:
    """Fetch a child profile by id."""

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM child_profiles WHERE id = ?", (child_id,))
        row = await cur.fetchone()
    if row is None:
        return None
    return _child_row_to_response(row)


async def get_profiles_bundle(user: UserResponse) -> ProfilesResponse:
    """Current user plus any visible child profiles."""

    return ProfilesResponse(user=user, children=await list_child_profiles_for_user(user))


async def request_password_reset(email: str) -> PasswordResetResponse:
    """Create a one-time password reset token.

    When SMTP is configured, the reset link is emailed to the user and the token
    is NOT returned in the response. When SMTP is absent (dev/demo), the token is
    returned in the response so the flow can still be exercised without mail.
    """

    await _ensure_schema()
    user = await get_user_by_email(email)
    if user is None:
        return PasswordResetResponse(
            status="ok",
            message="If the account exists, a reset token has been created.",
            reset_token=None,
        )

    token_id = new_reset_token_id()
    secret = secrets.token_urlsafe(24)
    token = f"{token_id}.{secret}"
    now = utcnow()
    expires = now + RESET_TTL
    async with aiosqlite.connect(_db_path) as db:
        await db.execute(
            """
            INSERT INTO password_reset_tokens (
                id, user_id, token_hash, created_at, expires_at, consumed_at
            ) VALUES (?, ?, ?, ?, ?, NULL)
            """,
            (token_id, user.id, _hash_password(secret), now.isoformat(), expires.isoformat()),
        )
        await db.commit()

    # Attempt email delivery when SMTP is configured; fall back to returning the
    # token in the response (dev/demo) when it is not.
    from edututor_api.services.email import send_email
    from edututor_api.services.smtp_health import smtp_configured

    if smtp_configured():
        try:
            await send_email(
                to_addr=user.email,
                subject="Reset your iKnow password",
                text_body=(
                    f"Hi {user.name},\n\n"
                    f"A password reset was requested for your iKnow account.\n\n"
                    f"Your reset token is: {token}\n\n"
                    f"This token expires in 24 hours. If you did not request this, "
                    f"you can safely ignore this email.\n"
                ),
            )
            return PasswordResetResponse(
                status="ok",
                message="If the account exists, a reset email has been sent.",
                reset_token=None,
            )
        except Exception:  # noqa: BLE001 — email failure must not block the reset flow
            # Fall through and return the token so the user is not locked out.
            pass

    return PasswordResetResponse(
        status="ok",
        message="Reset token generated. Use it to confirm the password change.",
        reset_token=token,
    )




def _invalid_token_response() -> PasswordResetResponse:
    return PasswordResetResponse(status="error", message="Invalid reset token", reset_token=None)


def _used_token_response() -> PasswordResetResponse:
    return PasswordResetResponse(
        status="error", message="Reset token already used", reset_token=None
    )


def _expired_token_response() -> PasswordResetResponse:
    return PasswordResetResponse(status="error", message="Reset token expired", reset_token=None)
async def confirm_password_reset(token: str, new_password: str) -> PasswordResetResponse:
    """Redeem a reset token and update the user's password."""

    await _ensure_schema()
    if "." not in token:
        return _invalid_token_response()
    token_id, secret = token.split(".", 1)
    now = utcnow()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM password_reset_tokens WHERE id = ?", (token_id,))
        row = await cur.fetchone()
        if row is None:
            return _invalid_token_response()
        if row["consumed_at"] is not None:
            return _used_token_response()
        if datetime.fromisoformat(row["expires_at"]) < now:
            return _expired_token_response()
        if not _verify_password(secret, row["token_hash"]):
            return _invalid_token_response()
        await db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (_hash_password(new_password), row["user_id"]),
        )
        await db.execute(
            "UPDATE password_reset_tokens SET consumed_at = ? WHERE id = ?",
            (now.isoformat(), token_id),
        )
        await db.commit()
    return PasswordResetResponse(
        status="ok",
        message="Password updated successfully.",
        reset_token=None,
    )


async def change_password(user: UserResponse, body: ChangePasswordBody) -> PasswordResetResponse:
    """Change the logged-in user's password after verifying the current one."""

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT password_hash FROM users WHERE id = ?", (user.id,))
        row = await cur.fetchone()
        if row is None:
            raise LookupError("user not found")
        if not _verify_password(body.current_password, row["password_hash"]):
            raise ValueError("current password is incorrect")
        await db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (_hash_password(body.new_password), user.id),
        )
        await db.commit()
    return PasswordResetResponse(
        status="ok",
        message="Password updated successfully.",
        reset_token=None,
    )


async def convert_to_parent(user: UserResponse) -> UserResponse:
    """Promote a student account to a parent account.

    The student's chosen courses and name remain in the DB so they are still
    visible if the account is ever switched back (not supported yet). Any child
    profiles linked to this user remain unchanged.
    """

    if user.role != Role.STUDENT:
        raise ValueError("only student accounts can be converted to parent accounts")
    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        await db.execute(
            "UPDATE users SET role = ? WHERE id = ?",
            (Role.PARENT.value, user.id),
        )
        await db.commit()
    return user.model_copy(update={"role": Role.PARENT})


async def update_child_courses(
    parent: UserResponse,
    student_id: str,
    selected_pack_ids: list[str],
) -> dict[str, Any]:
    """Update the courses attached to a linked child account.

    Infers subjects from the selected packs. The parent must own the child
    profile and the child must be linked to a real student account.
    """

    if parent.role != Role.PARENT:
        raise PermissionError("parents only")
    await _ensure_schema()
    student = await get_user_by_id(student_id)
    if student is None or student.role != Role.STUDENT:
        raise LookupError("student not found")
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM child_profiles WHERE parent_id = ? AND linked_user_id = ?",
            (parent.id, student_id),
        )
        row = await cur.fetchone()
    if row is None:
        raise LookupError("child profile not found")

    # De-duplicate and cap length to match the student profile validator.
    selected_pack_ids = list(dict.fromkeys(selected_pack_ids))[:20]
    selected_subjects: list[str] = []
    # We do not have the pack registry here; the auth layer stays curriculum-agnostic.
    # Callers with registry access can patch subjects separately; the UI will infer
    # subjects from the pack ids via the catalogue.
    return await update_student_profile(
        student,
        StudentProfileSetup(
            selected_subjects=selected_subjects,
            selected_pack_ids=selected_pack_ids,
        ),
    )


async def link_child_by_email(parent: UserResponse, student_email: str) -> ChildProfileResponse:
    """Create or update a child profile linking an existing student account."""

    if parent.role != Role.PARENT:
        raise PermissionError("parents only")
    await _ensure_schema()
    student = await get_user_by_email(student_email)
    if student is None:
        raise LookupError("no student account with that email")
    if student.role != Role.STUDENT:
        raise LookupError("that email belongs to a parent account, not a student")

    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        # If a profile already exists for this parent+student, return it.
        cur = await db.execute(
            "SELECT * FROM child_profiles WHERE parent_id = ? AND linked_user_id = ?",
            (parent.id, student.id),
        )
        row = await cur.fetchone()
        if row is not None:
            return _child_row_to_response(row)

        now = utcnow()
        child_id = new_child_id()
        await db.execute(
            """
            INSERT INTO child_profiles (
                id, parent_id, name, email, curriculum, level,
                subject_focus, notes, linked_user_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                child_id,
                parent.id,
                student.name,
                student.email,
                "",
                "",
                "",
                "",
                student.id,
                now.isoformat(),
                now.isoformat(),
            ),
        )
        await db.commit()
        cur = await db.execute("SELECT * FROM child_profiles WHERE id = ?", (child_id,))
        row = await cur.fetchone()
    if row is None:
        raise RuntimeError("failed to create linked child profile")
    return _child_row_to_response(row)


async def unlink_child(parent: UserResponse, child_id: str) -> None:
    """Remove a parent-owned child profile."""

    if parent.role != Role.PARENT:
        raise PermissionError("parents only")
    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        cur = await db.execute(
            "DELETE FROM child_profiles WHERE id = ? AND parent_id = ?",
            (child_id, parent.id),
        )
        await db.commit()
        if cur.rowcount == 0:
            raise LookupError("child profile not found")


async def list_linked_children_for_parent(parent: UserResponse) -> list[ChildProfileResponse]:
    """Return the parent's child profiles that are linked to real student accounts."""

    if parent.role != Role.PARENT:
        raise PermissionError("parents only")
    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT * FROM child_profiles
               WHERE parent_id = ? AND linked_user_id IS NOT NULL
               ORDER BY created_at DESC""",
            (parent.id,),
        )
        rows = await cur.fetchall()
    return [_child_row_to_response(row) for row in rows]


# ---- admin ------------------------------------------------------------------


async def list_all_users() -> list[dict[str, Any]]:
    """Return every user (admin console). No password hashes are exposed."""

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users ORDER BY created_at DESC")
        rows = await cur.fetchall()
    return [
        {
            "id": row["id"],
            "email": row["email"],
            "role": row["role"],
            "name": row["name"],
            "curriculum": row["curriculum"],
            "year_level": row["year_level"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


async def admin_reset_password(user_id: str, new_password: str) -> str | None:
    """Set a new password for any user. Returns the user's email, or None if absent."""

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT email FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            return None
        await db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (_hash_password(new_password), user_id),
        )
        await db.commit()
        return str(row["email"])


async def admin_delete_user(user_id: str) -> str | None:
    """Delete a user and all their related rows. Returns the email, or None if absent."""

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT email FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            return None
        email = str(row["email"])
        for table, col in (
            ("parent_links", "parent_id"),
            ("parent_links", "student_id"),
            ("child_profiles", "parent_id"),
            ("child_profiles", "linked_user_id"),
            ("password_reset_tokens", "user_id"),
            ("link_requests", "parent_id"),
            ("link_requests", "student_id"),
            ("user_packs", "user_id"),
            ("user_subjects", "user_id"),
        ):
            await db.execute(f"DELETE FROM {table} WHERE {col} = ?", (user_id,))
        await db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        await db.commit()
        return email


async def admin_update_role(user_id: str, role: Role) -> tuple[str, Role] | None:
    """Change a user's role. Returns (email, role) or None if the user is absent."""

    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT email FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            return None
        await db.execute(
            "UPDATE users SET role = ? WHERE id = ?",
            (role.value, user_id),
        )
        await db.commit()
        return str(row["email"]), role


# ---- parent <-> student link consent ---------------------------------------


def _link_request_row_to_response(row: aiosqlite.Row) -> LinkRequestResponse:
    return LinkRequestResponse(
        id=row["id"],
        parent_id=row["parent_id"],
        parent_name=row["parent_name"],
        parent_email=row["parent_email"],
        student_id=row["student_id"],
        status=row["status"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


async def request_child_link(parent: UserResponse, student_email: str) -> LinkRequestResponse:
    """Create a pending link request that the student must approve.

    The parent is NOT linked until the student consents. If a pending request
    already exists for this parent+student, it is returned as-is (idempotent).
    """

    if parent.role != Role.PARENT:
        raise PermissionError("parents only")
    await _ensure_schema()
    student = await get_user_by_email(student_email)
    if student is None:
        raise LookupError("no student account with that email")
    if student.role != Role.STUDENT:
        raise LookupError("that email belongs to a parent account, not a student")

    now = utcnow()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        # Idempotent: return an existing pending request for this pair.
        cur = await db.execute(
            """
            SELECT lr.*, p.name AS parent_name, p.email AS parent_email
              FROM link_requests lr
              JOIN users p ON p.id = lr.parent_id
             WHERE lr.parent_id = ? AND lr.student_id = ? AND lr.status = 'pending'
            """,
            (parent.id, student.id),
        )
        row = await cur.fetchone()
        if row is not None:
            return _link_request_row_to_response(row)

        request_id = f"lr_{uuid4().hex[:16]}"
        await db.execute(
            """
            INSERT INTO link_requests (id, parent_id, student_id, status, created_at)
            VALUES (?, ?, ?, 'pending', ?)
            """,
            (request_id, parent.id, student.id, now.isoformat()),
        )
        await db.commit()
        cur = await db.execute(
            """
            SELECT lr.*, p.name AS parent_name, p.email AS parent_email
              FROM link_requests lr
              JOIN users p ON p.id = lr.parent_id
             WHERE lr.id = ?
            """,
            (request_id,),
        )
        row = await cur.fetchone()
    if row is None:
        raise RuntimeError("failed to create link request")
    return _link_request_row_to_response(row)


async def list_pending_link_requests(student: UserResponse) -> list[LinkRequestResponse]:
    """Return pending link requests addressed to this student."""

    if student.role != Role.STUDENT:
        raise PermissionError("students only")
    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT lr.*, p.name AS parent_name, p.email AS parent_email
              FROM link_requests lr
              JOIN users p ON p.id = lr.parent_id
             WHERE lr.student_id = ? AND lr.status = 'pending'
             ORDER BY lr.created_at DESC
            """,
            (student.id,),
        )
        rows = await cur.fetchall()
    return [_link_request_row_to_response(row) for row in rows]


async def respond_to_link_request(
    student: UserResponse, request_id: str, approve: bool
) -> LinkRequestResponse:
    """Approve or reject a pending link request addressed to this student.

    On approval, a linked child profile is created (or returned if it already
    exists) so the parent immediately sees the child in their dashboard.
    """

    if student.role != Role.STUDENT:
        raise PermissionError("students only")
    await _ensure_schema()
    now = utcnow()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT lr.*, p.name AS parent_name, p.email AS parent_email
              FROM link_requests lr
              JOIN users p ON p.id = lr.parent_id
             WHERE lr.id = ? AND lr.student_id = ? AND lr.status = 'pending'
            """,
            (request_id, student.id),
        )
        row = await cur.fetchone()
        if row is None:
            raise LookupError("link request not found")
        new_status = "approved" if approve else "rejected"
        await db.execute(
            "UPDATE link_requests SET status = ?, responded_at = ? WHERE id = ?",
            (new_status, now.isoformat(), request_id),
        )
        if approve:
            # Create the linked child profile if it does not already exist.
            cur = await db.execute(
                "SELECT * FROM child_profiles WHERE parent_id = ? AND linked_user_id = ?",
                (row["parent_id"], student.id),
            )
            existing = await cur.fetchone()
            if existing is None:
                child_id = new_child_id()
                await db.execute(
                    """
                    INSERT INTO child_profiles (
                        id, parent_id, name, email, curriculum, level,
                        subject_focus, notes, linked_user_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, '', '', '', '', ?, ?, ?)
                    """,
                    (
                        child_id,
                        row["parent_id"],
                        student.name,
                        student.email,
                        student.id,
                        now.isoformat(),
                        now.isoformat(),
                    ),
                )
        await db.commit()
        cur = await db.execute(
            """
            SELECT lr.*, p.name AS parent_name, p.email AS parent_email
              FROM link_requests lr
              JOIN users p ON p.id = lr.parent_id
             WHERE lr.id = ?
            """,
            (request_id,),
        )
        row = await cur.fetchone()
    if row is None:
        raise RuntimeError("failed to update link request")
    return _link_request_row_to_response(row)


async def create_child_account(
    parent: UserResponse, data: CreateChildAccountBody
) -> tuple[ChildProfileResponse, UserResponse]:
    """Create a brand-new student account for a child and auto-link it to the parent.

    Returns (child_profile, student_user). Raises ValueError on duplicate email.
    """

    if parent.role != Role.PARENT:
        raise PermissionError("parents only")
    await _ensure_schema()
    student = await register_user(
        UserCreate(
            email=data.email,
            password=data.password,
            name=data.name,
            role=Role.STUDENT,
        )
    )
    child = await link_child_by_email(parent, data.email)
    return child, student
