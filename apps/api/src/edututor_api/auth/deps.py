"""FastAPI auth dependencies: resolve the current user from the session cookie and
enforce roles (RBAC). This is what makes the student/parent/admin split *real* access
control rather than a UI toggle.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, Request, status
from sqlmodel.ext.asyncio.session import AsyncSession

from edututor_api.auth.security import read_session
from edututor_api.auth.service import get_by_id
from edututor_api.db import get_session
from edututor_api.models.db.user import Role, User

SESSION_COOKIE = "iknow_session"


async def current_user_optional(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    uid = read_session(token)
    if not uid:
        return None
    user = await get_by_id(session, uid)
    if user is None or not user.is_active:
        return None
    return user


async def require_user(
    user: User | None = Depends(current_user_optional),
) -> User:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="login required")
    return user


def require_role(*allowed: Role) -> Callable[..., Awaitable[User]]:
    """Dependency factory: require the current user to hold one of `allowed` roles.
    Admin always passes."""

    async def _guard(user: User = Depends(require_user)) -> User:
        if user.role is Role.ADMIN or user.role in allowed:
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"requires role: {', '.join(r.value for r in allowed)}",
        )

    return _guard
