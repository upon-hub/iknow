"""Auth router: POST /auth/register, POST /auth/login, POST /auth/logout, GET /auth/me.

Session tokens are signed JWTs carried in an httponly cookie (iknow_session).
Logout clears the cookie client-side; the JWT is stateless so no server-side
revocation list is needed for S1.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status

from edututor_api.auth.dependency import SESSION_COOKIE, current_user
from edututor_api.auth.models import UserCreate, UserLogin, UserResponse
from edututor_api.auth.service import (
    authenticate_user,
    create_session_token,
    register_user,
)
from edututor_api.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])

# Cookie attributes. `secure` is only set in production (behind HTTPS).
_COOKIE_MAX_AGE = 7 * 24 * 60 * 60  # 7 days, in seconds


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=_COOKIE_MAX_AGE,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(body: UserCreate, response: Response) -> UserResponse:
    try:
        user = await register_user(body)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    token = create_session_token(user)
    _set_session_cookie(response, token)
    return user


@router.post("/login", response_model=UserResponse)
async def login(body: UserLogin, response: Response) -> UserResponse:
    user = await authenticate_user(body.email, body.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid email or password",
        )
    token = create_session_token(user)
    _set_session_cookie(response, token)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response) -> Response:
    _clear_session_cookie(response)
    return response


@router.get("/me", response_model=UserResponse)
async def me(user: UserResponse = Depends(current_user)) -> UserResponse:
    return user
