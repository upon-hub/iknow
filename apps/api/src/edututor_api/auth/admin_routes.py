"""Admin router: user management console (list, reset password, delete).

Guarded by `current_admin` — only users whose email is in `settings.admin_emails`
may access these endpoints. When `admin_emails` is empty, every request is 403.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from edututor_api.auth.dependency import current_admin
from edututor_api.auth.models import (
    AdminDeleteUserBody,
    AdminDeleteUserResponse,
    AdminResetPasswordBody,
    AdminResetPasswordResponse,
    AdminUpdateRoleBody,
    AdminUpdateRoleResponse,
    AdminUserListResponse,
    AdminUserResponse,
    UserResponse,
)
from edututor_api.auth.service import (
    admin_delete_user,
    admin_reset_password,
    admin_update_role,
    list_all_users,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=AdminUserListResponse)
async def admin_list_users(
    _admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> AdminUserListResponse:
    users = await list_all_users()
    return AdminUserListResponse(
        users=[AdminUserResponse(**u) for u in users],
        total=len(users),
    )


@router.post("/users/reset-password", response_model=AdminResetPasswordResponse)
async def admin_reset_user_password(
    body: AdminResetPasswordBody,
    _admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> AdminResetPasswordResponse:
    email = await admin_reset_password(body.user_id, body.new_password)
    if email is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="user not found",
        )
    return AdminResetPasswordResponse(
        status="ok",
        message="Password updated.",
        email=email,
    )


@router.post("/users/delete", response_model=AdminDeleteUserResponse)
async def admin_delete_user_account(
    body: AdminDeleteUserBody,
    _admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> AdminDeleteUserResponse:
    email = await admin_delete_user(body.user_id)
    if email is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="user not found",
        )
    return AdminDeleteUserResponse(
        status="ok",
        message="Account deleted.",
        deleted_email=email,
    )


@router.post("/users/update-role", response_model=AdminUpdateRoleResponse)
async def admin_update_user_role(
    body: AdminUpdateRoleBody,
    _admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> AdminUpdateRoleResponse:
    result = await admin_update_role(body.user_id, body.role)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="user not found",
        )
    email, role = result
    return AdminUpdateRoleResponse(
        status="ok",
        message="Role updated.",
        email=email,
        role=role,
    )
