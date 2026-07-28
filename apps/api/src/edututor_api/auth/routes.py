"""Auth router: register, login, logout, me, child profiles, password reset."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status

from edututor_api.auth.dependency import SESSION_COOKIE, current_parent, current_user
from edututor_api.auth.models import (
    ChildProfileCreate,
    ChildProfileResponse,
    ChildProfileUpdate,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetResponse,
    ProfilesResponse,
    Role,
    StudentProfileResponse,
    StudentProfileSetup,
    UserCreate,
    UserLogin,
    UserResponse,
)
from edututor_api.auth.service import (
    authenticate_user,
    confirm_password_reset,
    create_child_profile,
    create_session_token,
    get_profiles_bundle,
    get_student_profile,
    list_child_profiles_for_user,
    register_user,
    request_password_reset,
    update_child_profile,
    update_student_profile,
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
async def logout(response: Response) -> None:
    _clear_session_cookie(response)


@router.get("/me", response_model=UserResponse)
async def me(user: UserResponse = Depends(current_user)) -> UserResponse:  # noqa: B008
    return user


@router.get("/profiles", response_model=ProfilesResponse)
async def profiles(user: UserResponse = Depends(current_user)) -> ProfilesResponse:  # noqa: B008
    return await get_profiles_bundle(user)


@router.get("/profile", response_model=StudentProfileResponse)
async def read_student_profile(
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> StudentProfileResponse:
    if user.role != Role.STUDENT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="students only")
    return StudentProfileResponse(**await get_student_profile(user))


@router.patch("/profile", response_model=StudentProfileResponse)
async def edit_student_profile(
    body: StudentProfileSetup,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> StudentProfileResponse:
    if user.role != Role.STUDENT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="students only")
    try:
        return StudentProfileResponse(**await update_student_profile(user, body))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/children", response_model=ChildProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_child(
    body: ChildProfileCreate,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> ChildProfileResponse:
    try:
        return await create_child_profile(parent, body)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/children/{child_id}", response_model=ChildProfileResponse)
async def edit_child(
    child_id: str,
    body: ChildProfileUpdate,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> ChildProfileResponse:
    try:
        return await update_child_profile(parent, child_id, body)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/children", response_model=list[ChildProfileResponse])
async def children(user: UserResponse = Depends(current_user)) -> list[ChildProfileResponse]:  # noqa: B008
    return await list_child_profiles_for_user(user)


@router.post("/password-reset/request", response_model=PasswordResetResponse)
async def password_reset_request(body: PasswordResetRequest) -> PasswordResetResponse:
    return await request_password_reset(body.email)


@router.post("/password-reset/confirm", response_model=PasswordResetResponse)
async def password_reset_confirm(body: PasswordResetConfirm) -> PasswordResetResponse:
    return await confirm_password_reset(body.token, body.new_password)