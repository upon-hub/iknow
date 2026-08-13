"""Auth router: register, login, MFA, logout, me, child profiles, password reset."""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status

from edututor_api.auth.dependency import SESSION_COOKIE, current_parent, current_user
from edututor_api.auth.models import (
    BecomeParentResponse,
    ChangePasswordBody,
    ChildProfileCreate,
    ChildProfileResponse,
    ChildProfileUpdate,
    LoginResponse,
    MfaDisableBody,
    MfaEnrolConfirm,
    MfaEnrolConfirmResponse,
    MfaEnrolStartResponse,
    MfaStatusResponse,
    MfaVerifyBody,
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
    SCOPE_MFA_CHALLENGE,
    AccountDisabledError,
    authenticate_user,
    change_password,
    confirm_password_reset,
    convert_to_parent,
    create_child_profile,
    create_mfa_challenge_token,
    create_session_token,
    get_profiles_bundle,
    get_student_profile,
    get_user_by_id,
    list_child_profiles_for_user,
    record_login,
    register_user,
    request_password_reset,
    unlink_child,
    update_child_profile,
    update_student_profile,
    verify_session_token,
)
from edututor_api.config import settings
from edututor_api.security.pii import hash_identifier
from edututor_api.security.ratelimit import login_limiter, mfa_limiter, password_reset_limiter

router = APIRouter(prefix="/auth", tags=["auth"])

# Cookie attributes. `secure` is only set in production (behind HTTPS).
_COOKIE_MAX_AGE = 7 * 24 * 60 * 60  # 7 days, in seconds
MFA_COOKIE = "iknow_mfa_challenge"
_MFA_COOKIE_MAX_AGE = 5 * 60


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


def _set_mfa_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=MFA_COOKIE,
        value=token,
        max_age=_MFA_COOKIE_MAX_AGE,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        path="/",
    )


def _clear_mfa_cookie(response: Response) -> None:
    response.delete_cookie(MFA_COOKIE, path="/")


def _rate_limit_key(request: Request, subject: str) -> str:
    """Bucket credential attempts per account *and* per client.

    Keying on the account alone would let an attacker lock a victim out; keying
    on the client alone is trivially defeated. Combining them limits guessing
    against one account from one source, which is the shape of the attack.
    """

    client = request.client.host if request.client else ""
    return f"{subject.lower()}|{hash_identifier(client)}"


def _too_many(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many attempts. Wait a moment and try again.",
        headers={"Retry-After": str(retry_after)},
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(body: UserCreate, response: Response) -> UserResponse:
    if body.role == Role.ADMIN:
        # Admin is granted, never claimed.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts cannot be self-registered.",
        )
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


@router.post("/login", response_model=LoginResponse)
async def login(body: UserLogin, request: Request, response: Response) -> LoginResponse:
    """Password step.

    On an MFA-enrolled account no session is issued here: the response carries
    ``mfa_required`` and a short-lived challenge cookie, and the caller must
    complete ``/auth/mfa/verify``.
    """

    from edututor_api.auth.mfa_service import is_mfa_active

    key = _rate_limit_key(request, str(body.email))
    decision = login_limiter.check(key)
    if not decision.allowed:
        raise _too_many(decision.retry_after_seconds)

    try:
        user = await authenticate_user(body.email, body.password)
    except AccountDisabledError as exc:
        # Credentials were right, so the account exists — saying why is not a leak
        # and saves a support round-trip.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This account is {exc.status.value}."
            + (f" {exc.reason}" if exc.reason else ""),
        ) from exc

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    login_limiter.reset(key)

    if await is_mfa_active(user.id):
        _set_mfa_cookie(response, create_mfa_challenge_token(user))
        return LoginResponse(mfa_required=True, user=None)

    _set_session_cookie(response, create_session_token(user, mfa_verified=False))
    return LoginResponse(mfa_required=False, user=user)


@router.post("/mfa/verify", response_model=LoginResponse)
async def mfa_verify(
    body: MfaVerifyBody,
    request: Request,
    response: Response,
    iknow_mfa_challenge: str | None = Cookie(default=None),
) -> LoginResponse:
    """Second step of login: exchange a TOTP or recovery code for a session."""

    from edututor_api.auth.mfa_service import verify_login_code

    if not iknow_mfa_challenge:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Start again from the sign-in screen.",
        )
    claims = verify_session_token(iknow_mfa_challenge, scope=SCOPE_MFA_CHALLENGE)
    if claims is None or not claims.get("sub"):
        _clear_mfa_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="That sign-in attempt expired. Start again.",
        )

    user_id = str(claims["sub"])
    decision = mfa_limiter.check(_rate_limit_key(request, user_id))
    if not decision.allowed:
        raise _too_many(decision.retry_after_seconds)

    if not await verify_login_code(user_id, body.code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="That code is not valid.",
        )

    user = await get_user_by_id(user_id)
    if user is None:
        _clear_mfa_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="user no longer exists"
        )

    mfa_limiter.reset(_rate_limit_key(request, user_id))
    await record_login(user.id)
    _clear_mfa_cookie(response)
    _set_session_cookie(response, create_session_token(user, mfa_verified=True))
    return LoginResponse(mfa_required=False, user=user)


@router.get("/mfa", response_model=MfaStatusResponse)
async def mfa_status(user: UserResponse = Depends(current_user)) -> MfaStatusResponse:  # noqa: B008
    from edututor_api.auth.mfa_service import (
        confirmed_at,
        is_mfa_active,
        mfa_required_for,
        recovery_codes_remaining,
    )

    active = await is_mfa_active(user.id)
    return MfaStatusResponse(
        enabled=active,
        confirmed_at=await confirmed_at(user.id) if active else None,
        recovery_codes_remaining=await recovery_codes_remaining(user.id) if active else 0,
        required_for_role=await mfa_required_for(user),
    )


@router.post("/mfa/enrol", response_model=MfaEnrolStartResponse)
async def mfa_enrol(
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> MfaEnrolStartResponse:
    """Issue a TOTP seed. MFA is not active until ``/auth/mfa/enrol/confirm``."""

    from edututor_api.auth.mfa_service import begin_enrolment

    secret, uri, already = await begin_enrolment(user)
    if already:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="MFA is already enabled. Disable it first to re-enrol.",
        )
    return MfaEnrolStartResponse(secret=secret, provisioning_uri=uri, already_enrolled=False)


@router.post("/mfa/enrol/confirm", response_model=MfaEnrolConfirmResponse)
async def mfa_enrol_confirm(
    body: MfaEnrolConfirm,
    request: Request,
    response: Response,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> MfaEnrolConfirmResponse:
    """Activate MFA and return the recovery codes — shown exactly once."""

    from edututor_api.auth.mfa_service import MfaError, confirm_enrolment

    decision = mfa_limiter.check(_rate_limit_key(request, user.id))
    if not decision.allowed:
        raise _too_many(decision.retry_after_seconds)
    try:
        codes = await confirm_enrolment(user, body.code)
    except MfaError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    # Re-issue the session so it carries the second factor; otherwise an admin
    # would enrol and still be locked out of the console until the next sign-in.
    _set_session_cookie(
        response,
        create_session_token(user.model_copy(update={"mfa_enabled": True}), mfa_verified=True),
    )
    return MfaEnrolConfirmResponse(enabled=True, recovery_codes=codes)


@router.post("/mfa/disable")
async def mfa_disable(
    body: MfaDisableBody,
    user: UserResponse = Depends(current_user),  # noqa: B008
) -> dict[str, str]:
    """Turn MFA off. Re-checks the password, so a stolen session cannot do it."""

    from edututor_api.auth.mfa_service import disable_mfa

    try:
        confirmed = await authenticate_user(str(user.email), body.password)
    except AccountDisabledError:
        confirmed = None
    if confirmed is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="That password is not correct."
        )
    await disable_mfa(user.id)
    return {"status": "disabled"}


@router.post("/logout")
async def logout(response: Response) -> dict[str, str]:
    _clear_session_cookie(response)
    _clear_mfa_cookie(response)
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


@router.post("/password-reset/request", response_model=PasswordResetResponse)
async def password_reset_request(
    body: PasswordResetRequest, request: Request
) -> PasswordResetResponse:
    """Mail a one-time reset code.

    Rate limited, and the response is identical whether or not the address is
    registered, so this cannot be used to enumerate accounts.
    """

    decision = password_reset_limiter.check(_rate_limit_key(request, str(body.email)))
    if not decision.allowed:
        raise _too_many(decision.retry_after_seconds)
    return await request_password_reset(body.email)


@router.post("/password-reset/confirm", response_model=PasswordResetResponse)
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
