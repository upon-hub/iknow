"""Auth service: SQLite user storage, argon2 hashing, signed session tokens.

The SQLite file lives under the app's data dir (same place as events.jsonl).
Tables are created lazily on first use, so no separate migration step is
needed for S1. The interface is async (aiosqlite) so swapping in asyncpg +
Postgres later (S1 target) is a drop-in.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiosqlite
from jose import JWTError, jwt
from passlib.context import CryptContext

from edututor_api.auth.models import (
    Role,
    UserCreate,
    UserResponse,
    new_user_id,
    utcnow,
)

# ---- config -----------------------------------------------------------------

# The secret used to sign session JWTs. In production this MUST be set via env.
# We default to a dev-only constant so the app runs out of the box; the tests
# override it via init_auth().
_DEFAULT_SECRET = "dev-only-secret-change-me"
JWT_ALG = "HS256"
SESSION_TTL = timedelta(days=7)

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
    """Create the users table if it doesn't exist (idempotent)."""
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
                    created_at    TEXT NOT NULL
                )
                """
            )
            await db.commit()
        _initialised = True


def _hash_password(password: str) -> str:
    return _pwd.hash(password)


def _verify_password(password: str, hashed: str) -> bool:
    return _pwd.verify(password, hashed)


# ---- token (JWT) helpers ----------------------------------------------------

def create_session_token(user: UserResponse) -> str:
    """Sign a JWT carrying the user id + role. Expires in SESSION_TTL."""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user.id,
        "email": user.email,
        "role": user.role.value,
        "name": user.name,
        "iat": int(now.timestamp()),
        "exp": int((now + SESSION_TTL).timestamp()),
    }
    return jwt.encode(payload, _secret, algorithm=JWT_ALG)


def verify_session_token(token: str) -> dict[str, Any] | None:
    """Return the decoded claims if the token is valid, else None."""
    try:
        claims = jwt.decode(token, _secret, algorithms=[JWT_ALG])
    except JWTError:
        return None
    return claims


# ---- CRUD -------------------------------------------------------------------

async def register_user(data: UserCreate) -> UserResponse:
    """Create a new user. Raises ValueError on duplicate email."""
    await _ensure_schema()
    user = UserResponse(
        id=new_user_id(),
        email=data.email,
        role=data.role,
        name=data.name,
        created_at=utcnow(),
    )
    async with aiosqlite.connect(_db_path) as db:
        try:
            await db.execute(
                "INSERT INTO users (id, email, password_hash, role, name, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    user.id,
                    user.email,
                    _hash_password(data.password),
                    user.role.value,
                    user.name,
                    user.created_at.isoformat(),
                ),
            )
            await db.commit()
        except aiosqlite.IntegrityError as exc:
            raise ValueError(f"email already registered: {data.email}") from exc
    return user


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

    return UserResponse(
        id=row["id"],
        email=row["email"],
        role=Role(row["role"]),
        name=row["name"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


async def get_user_by_id(user_id: str) -> UserResponse | None:
    """Look up a user by id (used by the session dependency)."""
    await _ensure_schema()
    async with aiosqlite.connect(_db_path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()

    if row is None:
        return None
    return UserResponse(
        id=row["id"],
        email=row["email"],
        role=Role(row["role"]),
        name=row["name"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )
