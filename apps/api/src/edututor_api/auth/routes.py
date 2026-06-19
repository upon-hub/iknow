"""Auth HTTP routes: register, login, logout, me.

Sets a signed httponly session cookie on login/register. These power the real
login wall; the Next.js frontend (S1 frontend) calls these endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlmodel.ext.asyncio.session import AsyncSession

from edututor_api.auth import service
from edututor_api.auth.deps import SESSION_COOKIE, current_user_optional, require_user
from edututor_api.auth.security import SESSION_MAX_AGE_SECONDS, issue_session
from edututor_api.config import settings
from edututor_api.db import get_session
from edututor_api.models.db.user import Role, User

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Cookie is 'secure' (HTTPS-only) in production; off for local http/tests.
_SECURE_COOKIE = settings.cookie_secure


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str = ""
    # Public self-registration creates a parent (the paying account). Students are
    # created by a parent in S2; admins only via seed/admin tools.
    role: Role = Role.PARENT


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    role: Role
    display_name: str
    is_verified: bool

    @classmethod
    def of(cls, u: User) -> UserOut:
        return cls(
            id=u.id,
            email=u.email,
            role=u.role,
            display_name=u.display_name,
            is_verified=u.is_verified,
        )


def _set_session_cookie(response: Response, user_id: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=issue_session(user_id),
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=_SECURE_COOKIE,
        samesite="lax",
        path="/",
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(
    req: RegisterRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    # Self-registration may only create a parent account (never admin/student).
    role = Role.PARENT if req.role is Role.ADMIN else req.role
    try:
        user = await service.register_user(
            session,
            email=req.email,
            password=req.password,
            role=role,
            display_name=req.display_name,
        )
    except service.EmailExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="email already registered"
        ) from None
    _set_session_cookie(response, user.id)
    return UserOut.of(user)


@router.post("/login", response_model=UserOut)
async def login(
    req: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    user = await service.authenticate(session, email=req.email, password=req.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid email or password"
        )
    _set_session_cookie(response, user.id)
    return UserOut.of(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(require_user)) -> UserOut:
    return UserOut.of(user)


@router.get("/session")
async def session_status(
    user: User | None = Depends(current_user_optional),
) -> dict[str, object]:
    """Lightweight check the frontend can poll without a 401."""
    return {
        "authenticated": user is not None,
        "user": UserOut.of(user).model_dump() if user else None,
    }
