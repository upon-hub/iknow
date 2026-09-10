"""FastAPI dependencies for auth: current_user, parent-only guard.

Reads the signed session cookie, verifies the JWT, returns the live user.
`current_parent` layers a role check on top.
"""

from __future__ import annotations

from fastapi import Cookie, Depends, HTTPException, status

from edututor_api.auth.models import Role
from edututor_api.auth.service import get_user_by_id, verify_session_token

SESSION_COOKIE = "iknow_session"


async def current_user(iknow_session: str | None = Cookie(default=None)) -> CurrentUser:
    """Resolve the authenticated user from the session cookie."""
    if not iknow_session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="not authenticated",
        )
    claims = verify_session_token(iknow_session)
    if claims is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or expired session",
        )
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="malformed session token",
        )
    user = await get_user_by_id(user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="user no longer exists",
        )
    return user


async def current_parent(user: CurrentUser = Depends(current_user)) -> CurrentUser:  # noqa: B008
    """Layered guard: only parents pass."""
    if user.role != Role.PARENT:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="parents only",
        )
    return user


async def current_admin(user: CurrentUser = Depends(current_user)) -> CurrentUser:  # noqa: B008
    """Layered guard: only users whose email is in the admin allow-list pass."""
    from edututor_api.config import settings

    allowed = {e.strip().lower() for e in settings.admin_emails.split(",") if e.strip()}
    if not allowed or user.email.lower() not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="admin only",
        )
    return user


# Late import to avoid a circular reference at module load: the dependency
# functions return a UserResponse, but `current_user` is defined before the
# import resolves. Using a string annotation + this import keeps mypy happy.
from edututor_api.auth.models import UserResponse as CurrentUser  # noqa: E402
