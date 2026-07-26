"""Pydantic models for the auth surface (S1).

These cover register/login, password reset, and parent-owned child profiles.
The DB stores a few more fields than are serialised here, but the public
responses stay compact and safe.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, EmailStr, Field


class Role(StrEnum):
    """User roles. `parent` can view student rollups; `student` does sessions."""

    PARENT = "parent"
    STUDENT = "student"


class UserCreate(BaseModel):
    """POST /auth/register body."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=120)
    role: Role = Role.STUDENT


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
    created_at: datetime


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


class ProfilesResponse(BaseModel):
    """Current user profile plus any parent-owned child profiles."""

    user: UserResponse
    children: list[ChildProfileResponse] = Field(default_factory=list)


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
