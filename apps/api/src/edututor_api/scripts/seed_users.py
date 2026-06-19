"""Seed initial accounts (idempotent).

Creates an admin/parent account and the two pilot students if they don't exist.
Passwords come from env so nothing secret is committed:

    SEED_PARENT_EMAIL=you@iknow.co.nz SEED_PARENT_PASSWORD=... \
    uv run python -m edututor_api.scripts.seed_users

Safe to run repeatedly — existing emails are skipped.
"""

from __future__ import annotations

import asyncio
import os

from sqlmodel.ext.asyncio.session import AsyncSession

from edututor_api.auth import service
from edututor_api.config import settings
from edututor_api.db import create_all, engine
from edututor_api.models.db.user import Role


async def _seed_one(
    session: AsyncSession, *, email: str | None, password: str | None, role: Role, name: str
) -> None:
    if not email or not password:
        print(f"skip {role.value} '{name}': set its SEED_* env vars to create it")
        return
    if await service.get_by_email(session, email):
        print(f"exists: {email} ({role.value})")
        return
    await service.register_user(
        session, email=email, password=password, role=role, display_name=name, is_verified=True
    )
    print(f"created: {email} ({role.value})")


async def main() -> None:
    # For SQLite dev this ensures tables exist; Postgres is migrated by Alembic first.
    if settings.normalized_database_url.startswith("sqlite"):
        await create_all()

    from sqlalchemy.ext.asyncio import async_sessionmaker

    maker = async_sessionmaker(engine(), class_=AsyncSession, expire_on_commit=False)
    async with maker() as session:
        await _seed_one(
            session,
            email=os.getenv("SEED_PARENT_EMAIL"),
            password=os.getenv("SEED_PARENT_PASSWORD"),
            role=Role.ADMIN,  # the founder account is admin (can do everything)
            name=os.getenv("SEED_PARENT_NAME", "Parent"),
        )
        await _seed_one(
            session,
            email=os.getenv("SEED_STUDENT_A_EMAIL"),
            password=os.getenv("SEED_STUDENT_A_PASSWORD"),
            role=Role.STUDENT,
            name=os.getenv("SEED_STUDENT_A_NAME", "Student A"),
        )
        await _seed_one(
            session,
            email=os.getenv("SEED_STUDENT_B_EMAIL"),
            password=os.getenv("SEED_STUDENT_B_PASSWORD"),
            role=Role.STUDENT,
            name=os.getenv("SEED_STUDENT_B_NAME", "Student B"),
        )


if __name__ == "__main__":
    asyncio.run(main())
