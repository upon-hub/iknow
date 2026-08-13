"""The admin guard.

Three conditions, all of which must hold:

1. a valid session cookie for an **active** account;
2. the ``admin`` role;
3. a second factor — the session was established behind MFA, and the account
   actually has MFA enrolled.

Condition 3 is what makes the console safe to expose: a stolen or forged
password alone cannot reach user records. It can be relaxed with
``admin_require_mfa=false`` for a local console, which the production startup
guard refuses.

Enrolment has to be reachable before MFA exists, so ``admin_pending_mfa`` lets an
admin through to the MFA endpoints only — never to any data route.
"""

from __future__ import annotations

from fastapi import Cookie, Depends, HTTPException, Request, status

from edututor_api.auth.models import AccountStatus, Role, UserResponse
from edututor_api.auth.service import get_user_by_id, verify_session_token
from edututor_api.config import settings

SESSION_COOKIE = "iknow_session"


async def _resolve(iknow_session: str | None) -> tuple[UserResponse, dict[str, object]]:
    if not iknow_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    claims = verify_session_token(iknow_session)
    if claims is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired session")
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "malformed session token")
    user = await get_user_by_id(str(user_id))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "user no longer exists")
    if user.status != AccountStatus.ACTIVE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"account is {user.status.value}")
    if user.role != Role.ADMIN:
        # Same status as any other role failure — the console does not confirm
        # to a non-admin that the route exists.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "administrators only")
    return user, claims


async def admin_pending_mfa(iknow_session: str | None = Cookie(default=None)) -> UserResponse:
    """An authenticated admin who may not have completed MFA yet.

    Only the MFA enrolment endpoints depend on this.
    """

    user, _ = await _resolve(iknow_session)
    return user


async def current_admin(iknow_session: str | None = Cookie(default=None)) -> UserResponse:
    """A fully authenticated, MFA-backed administrator."""

    from edututor_api.auth.mfa_service import is_mfa_active

    user, claims = await _resolve(iknow_session)
    if not settings.admin_require_mfa:
        return user

    if not await is_mfa_active(user.id):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "multi-factor authentication must be enrolled before using the admin console",
        )
    if not bool(claims.get("mfa")):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "this session predates your second factor — sign in again",
        )
    return user


def client_ip(request: Request) -> str | None:
    """Best-effort client address for the audit trail.

    ``X-Forwarded-For`` is honoured because the deployment sits behind a proxy;
    it is attacker-controlled, which is exactly why the value is only ever
    stored as a hash and never used for an access decision.
    """

    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


AdminUser = Depends(current_admin)
