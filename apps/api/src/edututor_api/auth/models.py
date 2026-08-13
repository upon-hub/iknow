"""Pydantic models for the auth surface (S1).

These cover register/login, password reset, and parent-owned child profiles.
The DB stores a few more fields than are serialised here, but the public
responses stay compact and safe.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, EmailStr, Field


class Role(StrEnum):
    """User roles. `parent` can view student rollups; `student` does sessions;
    `admin` reaches the administration surface and never appears in a session.

    Admin is never self-assignable: public registration rejects it, and the role
    is only granted by another admin or the bootstrap CLI.
    """

    PARENT = "parent"
    STUDENT = "student"
    ADMIN = "admin"


class AccountStatus(StrEnum):
    """Lifecycle of a user account, controlled from the admin surface."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


class Curriculum(StrEnum):
    """Senior-secondary curriculum paths available to students."""

    NCEA = "ncea"
    CAMBRIDGE = "cambridge"
    IB = "ib"


class YearLevel(StrEnum):
    """Secondary year levels supported by the platform."""

    Y09 = "year_9"
    Y10 = "year_10"
    Y11 = "year_11"
    Y12 = "year_12"
    Y13 = "year_13"


def _valid_year_for_curriculum(curriculum: str, year_level: str) -> bool:
    """Enforce curriculum-specific start years.

    Kept for legacy registration defaults; mixed-path profiles are now allowed.
    """

    if curriculum == "ncea":
        return year_level in {"year_11", "year_12", "year_13"}
    if curriculum == "ib":
        return year_level in {"year_12", "year_13"}
    return True


class UserCreate(BaseModel):
    """POST /auth/register body."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=120)
    role: Role = Role.STUDENT
    curriculum: Curriculum = Curriculum.NCEA
    year_level: YearLevel = YearLevel.Y11


class UserLogin(BaseModel):
    """POST /auth/login body."""

    email: EmailStr
    password: str


class UserResponse(BaseModel):
    """Public user shape returned by /auth/me and register/login responses."""

    id: str
    email: EmailStr
    role: Role
    name: str
    curriculum: str | None = None
    year_level: str | None = None
    created_at: datetime
    status: AccountStatus = AccountStatus.ACTIVE
    mfa_enabled: bool = False


class LoginResponse(BaseModel):
    """POST /auth/login result.

    When the account has MFA enrolled, ``user`` is withheld and ``mfa_required``
    is set: the caller holds a short-lived challenge cookie and must complete
    ``/auth/mfa/verify`` before any session exists.
    """

    mfa_required: bool = False
    user: UserResponse | None = None


class StudentProfileSetup(BaseModel):
    """Body for the student profile-setup endpoint.

    `curriculum` and `year_level` are optional defaults; the actual profile is
    the list of selected packs (and the subjects they imply). Mixed paths and
    mixed years are allowed.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    curriculum: Curriculum | None = None
    year_level: YearLevel | None = None
    selected_subjects: list[str] = Field(default_factory=list, max_length=20)
    selected_pack_ids: list[str] = Field(default_factory=list, max_length=20)


class StudentProfileResponse(BaseModel):
    """Read-model of the student's chosen courses."""

    curriculum: str | None
    year_level: str | None
    selected_subjects: list[str]
    selected_pack_ids: list[str]
    suggested_packs: list[dict[str, Any]] = Field(default_factory=list)


class ChildProfileCreate(BaseModel):
    """Create a parent-owned child profile record."""

    name: str = Field(min_length=1, max_length=120)
    email: EmailStr | None = None
    curriculum: str = Field(default="", max_length=80)
    level: str = Field(default="", max_length=40)
    subject_focus: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=500)


class ChildProfileUpdate(BaseModel):
    """Update a parent-owned child profile record."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    email: EmailStr | None = None
    curriculum: str | None = Field(default=None, max_length=80)
    level: str | None = Field(default=None, max_length=40)
    subject_focus: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


class ChildProfileResponse(BaseModel):
    """Public child-profile record used by the parent dashboard."""

    id: str
    parent_id: str
    name: str
    email: EmailStr | None = None
    curriculum: str
    level: str
    subject_focus: str
    notes: str
    linked_user_id: str | None = None
    created_at: datetime
    updated_at: datetime


class PasswordResetRequest(BaseModel):
    """Ask for a password reset token."""

    email: EmailStr


class PasswordResetConfirm(BaseModel):
    """Redeem a reset token and set a new password."""

    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordResetResponse(BaseModel):
    """Response for password-reset request/confirm flows.

    ``reset_token`` is populated only when ``expose_reset_token`` is enabled (a
    development convenience the production startup guard refuses). ``delivered``
    reports whether the email actually went out, without revealing whether the
    address belongs to an account.
    """

    status: str
    message: str
    reset_token: str | None = None
    delivered: bool = False


class ChangePasswordBody(BaseModel):
    """Change password while logged in."""

    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class BecomeParentResponse(BaseModel):
    """Result of converting the current student account into a parent account."""

    user: UserResponse
    message: str


class ProfilesResponse(BaseModel):
    """Current user profile plus any parent-owned child profiles."""

    user: UserResponse
    children: list[ChildProfileResponse] = Field(default_factory=list)


class MfaEnrolStartResponse(BaseModel):
    """Secret + provisioning URI, shown once while enrolling an authenticator."""

    secret: str
    provisioning_uri: str
    already_enrolled: bool = False


class MfaEnrolConfirm(BaseModel):
    """Prove the authenticator works before MFA is switched on."""

    code: str = Field(min_length=6, max_length=8)


class MfaEnrolConfirmResponse(BaseModel):
    """Recovery codes are returned exactly once, at confirmation."""

    enabled: bool
    recovery_codes: list[str] = Field(default_factory=list)


class MfaVerifyBody(BaseModel):
    """Complete a login challenge with a TOTP code or a recovery code."""

    code: str = Field(min_length=6, max_length=16)


class MfaStatusResponse(BaseModel):
    """Whether the current user has MFA active, and how many codes remain."""

    enabled: bool
    confirmed_at: datetime | None = None
    recovery_codes_remaining: int = 0
    required_for_role: bool = False


class MfaDisableBody(BaseModel):
    """Turning MFA off re-checks the password — a stolen session cannot do it."""

    password: str = Field(min_length=1)


def new_user_id() -> str:
    """Generate a stable, unique user id."""
    return f"user_{uuid4().hex[:16]}"



def new_child_id() -> str:
    return f"child_{uuid4().hex[:16]}"



def new_reset_token_id() -> str:
    return f"rst_{uuid4().hex[:12]}"



def utcnow() -> datetime:
    """Timezone-aware UTC now (Pydantic v2 serialises this with an offset)."""
    return datetime.now(UTC)
