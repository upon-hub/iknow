"""Pydantic models for the auth surface (S1).

These are the request/response shapes for register/login and the user record
returned by GET /auth/me. The DB schema mirrors UserRecord with an added
`password_hash` column that is never serialised.
"""

from __future__ import annotations

from datetime import datetime, timezone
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


def new_user_id() -> str:
    """Generate a stable, unique user id."""
    return f"user_{uuid4().hex[:16]}"


def utcnow() -> datetime:
    """Timezone-aware UTC now (Pydantic v2 serialises this with an offset)."""
    return datetime.now(timezone.utc)
