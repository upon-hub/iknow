"""User DB model (SQLModel) + role enum.

DB models live under models/db/ and are kept separate from Pydantic domain models
(CLAUDE.md convention). S1 only needs the user/identity table; families, students,
enrolments etc. arrive in S2/S3.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlmodel import Field, SQLModel


class Role(StrEnum):
    """Who the account is. Drives access control (RBAC)."""

    STUDENT = "student"
    PARENT = "parent"
    ADMIN = "admin"


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class User(SQLModel, table=True):
    """An account. Email is the login identity; password is argon2-hashed.

    `display_name` is what a student is shown as on a parent dashboard (never their
    raw answers). Parent↔student linking is added in S2 via a family table — for S1
    a student simply has a role and can run their own sessions keyed by user id.
    """

    __tablename__ = "users"

    id: str = Field(default_factory=_uuid, primary_key=True)
    email: str = Field(index=True, unique=True)
    password_hash: str
    role: Role = Field(default=Role.STUDENT, index=True)
    display_name: str = ""
    is_verified: bool = False
    is_active: bool = True
    created_at: datetime = Field(default_factory=_now)
