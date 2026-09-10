"""Auth router: register, login, logout, me, child profiles, password reset."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status

from edututor_api.auth.dependency import SESSION_COOKIE, current_parent, current_user
from edututor_api.auth.models import (
    ActiveCourseResponse,
    ActiveCourseUpdate,
    BecomeParentResponse,
    ChangePasswordBody,
    ChildProfileCreate,
    ChildProfileResponse,
    ChildProfileUpdate,
    CreateChildAccountBody,
    CreateChildAccountResponse,
    LinkRequestResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetResponse,
    ProfilesResponse,
    RequestChildLinkBody,
    RespondLinkRequestBody,
    StudentProfileResponse,
    StudentProfileSetup,
    UserCreate,
    UserLogin,
    UserResponse,
)
from edututor_api.auth.rate_limit import rate_limit
from edututor_api.auth.service import (
    authenticate_user,
    change_password,
    confirm_password_reset,
    convert_to_parent,
    create_child_account,
    create_child_profile,
    create_session_token,
    get_active_course,
    get_profiles_bundle,
    get_student_profile,
    list_child_profiles_for_user,
    list_pending_link_requests,
    register_user,
    request_child_link,
    request_password_reset,
    respond_to_link_request,
    set_active_course,
    unlink_child,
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


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(10, 600))],  # noqa: B008
)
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


@router.post(
    "/login",
    response_model=UserResponse,
    dependencies=[Depends(rate_limit(10, 300))],  # noqa: B008
)
async def login(body: UserLogin, response: Response) -> UserResponse:
    user = await authenticate_user(body.email, body.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    token = create_session_token(user)
    _set_session_cookie(response, token)
    return user


@router.post("/logout")
async def logout(response: Response) -> dict[str, str]:
    _clear_session_cookie(response)
    return {"status": "ok"}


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
    return StudentProfileResponse(**await get_student_profile(user))


@router.patch("/profile", response_model=StudentProfileResponse)
async def edit_student_profile(
    body: StudentProfileSetup,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> StudentProfileResponse:
    try:
        return StudentProfileResponse(**await update_student_profile(user, body))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/password-reset/request",
    response_model=PasswordResetResponse,
    dependencies=[Depends(rate_limit(5, 900))],  # noqa: B008
)
async def password_reset_request(body: PasswordResetRequest) -> PasswordResetResponse:
    return await request_password_reset(body.email)


@router.post(
    "/password-reset/confirm",
    response_model=PasswordResetResponse,
    dependencies=[Depends(rate_limit(10, 600))],  # noqa: B008
)
async def password_reset_confirm(body: PasswordResetConfirm) -> PasswordResetResponse:
    try:
        return await confirm_password_reset(body.token, body.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/change-password", response_model=PasswordResetResponse)
async def edit_password(
    body: ChangePasswordBody,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> PasswordResetResponse:
    try:
        return await change_password(user, body)
    except (LookupError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/active-course", response_model=ActiveCourseResponse)
async def read_active_course(
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> ActiveCourseResponse:
    return ActiveCourseResponse(**await get_active_course(user))


@router.put("/active-course", response_model=ActiveCourseResponse)
async def write_active_course(
    body: ActiveCourseUpdate,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> ActiveCourseResponse:
    return ActiveCourseResponse(
        **await set_active_course(user, body.pack_id, body.concept_id)
    )


@router.post("/children", response_model=ChildProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_child(
    body: ChildProfileCreate,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> ChildProfileResponse:
    return await create_child_profile(parent, body)


@router.patch("/children/{child_id}", response_model=ChildProfileResponse)
async def update_child(
    child_id: str,
    body: ChildProfileUpdate,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> ChildProfileResponse:
    return await update_child_profile(parent, child_id, body)


@router.get("/children", response_model=list[ChildProfileResponse])
async def list_children(
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> list[ChildProfileResponse]:
    return await list_child_profiles_for_user(user)


@router.delete("/children/{child_id}")
async def delete_child(
    child_id: str,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> dict[str, str]:
    try:
        await unlink_child(parent, child_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"status": "ok"}


@router.post("/become-parent", response_model=BecomeParentResponse)
async def become_parent(
    response: Response,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> BecomeParentResponse:
    """Convert the current student account into a parent account.

    After conversion the user can manage child profiles but can no longer start
    tutor sessions as a student. A fresh session cookie with the new role is issued.
    """
    try:
        updated = await convert_to_parent(user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    token = create_session_token(updated)
    _set_session_cookie(response, token)
    return BecomeParentResponse(
        user=updated,
        message="Account converted to parent. Sign in again if anything looks stale.",
    )


@router.post("/children/link-request", response_model=LinkRequestResponse)
async def request_link(
    body: RequestChildLinkBody,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> LinkRequestResponse:
    """Parent requests to link a student account; the student must approve."""
    try:
        return await request_child_link(parent, body.student_email.strip().lower())
    except (LookupError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/link-requests", response_model=list[LinkRequestResponse])
async def list_link_requests(
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> list[LinkRequestResponse]:
    """Pending link requests addressed to the current student."""
    try:
        return await list_pending_link_requests(user)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/link-requests/respond", response_model=LinkRequestResponse)
async def respond_link(
    body: RespondLinkRequestBody,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> LinkRequestResponse:
    """Student approves or rejects a pending link request."""
    try:
        return await respond_to_link_request(user, body.request_id, body.approve)
    except (LookupError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post(
    "/children/create-account",
    response_model=CreateChildAccountResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_child_account_route(
    body: CreateChildAccountBody,
    parent: UserResponse = Depends(current_parent),  # noqa: B008
) -> CreateChildAccountResponse:
    """Parent creates a brand-new student account for a child (auto-linked)."""
    try:
        child, student = await create_child_account(parent, body)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return CreateChildAccountResponse(
        child=child,
        student=student,
        message="Child account created and linked.",
    )
