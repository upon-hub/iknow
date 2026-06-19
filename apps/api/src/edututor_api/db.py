"""Database engine + session management (async SQLModel).

Production: PostgreSQL via DATABASE_URL (Fly Postgres). Dev/CI: SQLite file fallback
(see config). One async engine for the process; `get_session` is the FastAPI
dependency that yields a transactional session per request.

Schema is created/migrated by Alembic in production. For SQLite dev/tests we expose
`create_all` so a fresh file DB works with no migration step.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from edututor_api.config import settings

# echo stays off; flip via env if debugging SQL.
_engine: AsyncEngine = create_async_engine(
    settings.normalized_database_url,
    echo=False,
    pool_pre_ping=True,
    future=True,
)

_sessionmaker = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)


def engine() -> AsyncEngine:
    return _engine


async def create_all() -> None:
    """Create tables from SQLModel metadata. Used for SQLite dev/tests; production
    uses Alembic migrations instead."""
    # Import models so they register on SQLModel.metadata before create_all.
    from edututor_api.models.db import user  # noqa: F401

    async with _engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, committed on success."""
    async with _sessionmaker() as session:
        yield session
