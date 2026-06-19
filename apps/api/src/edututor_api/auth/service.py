"""Auth service: register and authenticate users against the DB.

Pure-ish data layer used by the route handlers. Keeps SQL out of the routes.
"""

from __future__ import annotations

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from edututor_api.auth.security import hash_password, verify_password
from edututor_api.models.db.user import Role, User


class EmailExistsError(Exception):
    pass


async def get_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.exec(select(User).where(User.email == email.lower().strip()))
    return result.first()


async def get_by_id(session: AsyncSession, user_id: str) -> User | None:
    return await session.get(User, user_id)


async def register_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    role: Role = Role.STUDENT,
    display_name: str = "",
    is_verified: bool = False,
) -> User:
    email = email.lower().strip()
    if await get_by_email(session, email):
        raise EmailExistsError(email)
    user = User(
        email=email,
        password_hash=hash_password(password),
        role=role,
        display_name=display_name or email.split("@")[0],
        is_verified=is_verified,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def authenticate(session: AsyncSession, *, email: str, password: str) -> User | None:
    user = await get_by_email(session, email)
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user
