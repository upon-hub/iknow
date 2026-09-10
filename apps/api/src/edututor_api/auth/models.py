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
    """User roles. `parent` can view student rollups; `student` does sessions."""

    PARENT = "parent"
    STUDENT = "student"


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
    """Response for password-reset request/confirm flows."""

    status: str
    message: str
    reset_token: str | None = None


class ChangePasswordBody(BaseModel):
    """Change password while logged in."""

    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class ActiveCourseUpdate(BaseModel):
    """Body for recording which course/concept the student currently has open.

    Persisted server-side (not localStorage) so the same account resumes into
    the same course regardless of which browser or device it signs in from.
    """

    pack_id: str | None = Field(default=None, max_length=200)
    concept_id: str | None = Field(default=None, max_length=200)


class ActiveCourseResponse(BaseModel):
    """The student's currently-open course/concept, if any."""

    pack_id: str | None = None
    concept_id: str | None = None


class BecomeParentResponse(BaseModel):
    """Result of converting the current student account into a parent account."""

    user: UserResponse
    message: str


class ProfilesResponse(BaseModel):
    """Current user profile plus any parent-owned child profiles."""

    user: UserResponse
    children: list[ChildProfileResponse] = Field(default_factory=list)


class AdminUserResponse(BaseModel):
    """Admin-facing user record (includes role + timestamps, no password hash)."""

    id: str
    email: EmailStr
    role: Role
    name: str
    curriculum: str | None = None
    year_level: str | None = None
    created_at: datetime


class AdminUserListResponse(BaseModel):
    """Full user list for the admin console."""

    users: list[AdminUserResponse]
    total: int


class AdminResetPasswordBody(BaseModel):
    """Admin-initiated password reset for any user."""

    user_id: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=8, max_length=128)


class AdminResetPasswordResponse(BaseModel):
    """Result of an admin password reset."""

    status: str
    message: str
    email: EmailStr | None = None


class AdminDeleteUserBody(BaseModel):
    """Admin-initiated account deletion."""

    user_id: str = Field(min_length=1, max_length=64)


class AdminDeleteUserResponse(BaseModel):
    """Result of an admin account deletion."""

    status: str
    message: str
    deleted_email: EmailStr | None = None


class AdminUpdateRoleBody(BaseModel):
    """Admin-initiated role change for any user (student <-> parent)."""

    user_id: str = Field(min_length=1, max_length=64)
    role: Role


class AdminUpdateRoleResponse(BaseModel):
    """Result of an admin role change."""

    status: str
    message: str
    email: EmailStr | None = None
    role: Role | None = None


class LinkRequestResponse(BaseModel):
    """A pending parent->student link request awaiting the student's consent."""

    id: str
    parent_id: str
    parent_name: str
    parent_email: EmailStr
    student_id: str
    status: str  # pending | approved | rejected
    created_at: datetime


class RequestChildLinkBody(BaseModel):
    """Parent asks to link a student account (requires the student's approval)."""

    student_email: EmailStr


class RespondLinkRequestBody(BaseModel):
    """Student approves or rejects a pending link request."""

    request_id: str = Field(min_length=1, max_length=64)
    approve: bool


class CreateChildAccountBody(BaseModel):
    """Parent creates a brand-new student account for their child."""

    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class CreateChildAccountResponse(BaseModel):
    """Result of a parent creating a child account (auto-linked)."""

    child: ChildProfileResponse
    student: UserResponse
    message: str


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
