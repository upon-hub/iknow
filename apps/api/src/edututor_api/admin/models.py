"""Request/response shapes for the administration API.

The listing models carry *masked* contact details. An admin who genuinely needs
the raw address calls the reveal endpoint, which is separately audited — so the
common case (scrolling a user list, reading a spend report) never puts a full
address on screen or in a screenshot.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field

from edututor_api.auth.models import AccountStatus, Role


class AdminUserSummary(BaseModel):
    """One row in the admin user list. Contact details are masked."""

    id: str
    email_masked: str
    name_masked: str
    role: Role
    status: AccountStatus
    curriculum: str | None = None
    year_level: str | None = None
    mfa_enabled: bool = False
    created_at: datetime
    last_login_at: datetime | None = None
    suspended_reason: str = ""
    plan_name: str | None = None
    subscription_status: str | None = None
    linked_parent_ids: list[str] = Field(default_factory=list)
    child_count: int = 0
    tokens_last_30d: int = 0


class AdminUserDetail(AdminUserSummary):
    """Single-user view: adds the quota picture and the model actually in force."""

    selected_pack_ids: list[str] = Field(default_factory=list)
    quota: dict[str, Any] = Field(default_factory=dict)
    effective_model_profile: dict[str, Any] | None = None
    recovery_codes_remaining: int = 0


class AdminUserCreate(BaseModel):
    """Create a user from the console (students, parents, or another admin)."""

    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    role: Role = Role.STUDENT
    password: str | None = Field(default=None, min_length=12, max_length=128)
    curriculum: str | None = Field(default=None, max_length=40)
    year_level: str | None = Field(default=None, max_length=40)
    send_invite: bool = True


class AdminUserCreateResponse(BaseModel):
    """The generated password is shown once, and only when mail is unavailable."""

    user: AdminUserSummary
    generated_password: str | None = None
    invite_sent: bool = False


class AdminUserUpdate(BaseModel):
    """Patch a user's profile fields. Omitted fields are left alone."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    email: EmailStr | None = None
    role: Role | None = None
    status: AccountStatus | None = None
    suspended_reason: str | None = Field(default=None, max_length=200)
    curriculum: str | None = Field(default=None, max_length=40)
    year_level: str | None = Field(default=None, max_length=40)


class AdminSetPasswordBody(BaseModel):
    """Set a user's password directly, or mail them a reset link instead."""

    new_password: str | None = Field(default=None, min_length=12, max_length=128)
    send_reset_email: bool = False


class RevealedContact(BaseModel):
    """Unmasked contact details — this response is audited."""

    user_id: str
    email: EmailStr
    name: str
    reason: str


class RevealRequest(BaseModel):
    """Reading raw PII requires a stated reason, which goes into the audit row."""

    reason: str = Field(min_length=3, max_length=200)


class SmtpSettingsBody(BaseModel):
    """Admin-maintained SMTP relay settings.

    ``password`` is write-only: send it to change it, omit it to keep the stored
    one, send an empty string to clear it. It is never returned by a read.
    """

    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    tls: bool | None = None
    user: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, max_length=255)
    from_address: str | None = Field(default=None, max_length=255)


class SmtpTestBody(BaseModel):
    """Send a test message to prove the relay works end to end."""

    to_address: EmailStr


class SmtpStatusResponse(BaseModel):
    """Effective SMTP configuration and reachability, with no credentials."""

    host: str | None = None
    port: int | None = None
    tls: bool = False
    user: str | None = None
    from_address: str | None = None
    password_set: bool = False
    source: str = "environment"
    overridden_keys: list[str] = Field(default_factory=list)
    configured: bool = False
    reachable: bool = False
    error: str | None = None


class ModelAssignmentBody(BaseModel):
    """Point a scope at a model profile. ``profile_id`` of null clears it."""

    scope: str = Field(pattern="^(global|plan|user)$")
    scope_id: str = Field(default="global", min_length=1, max_length=64)
    profile_id: str | None = None


class AdminOverview(BaseModel):
    """Landing-page counters for the console."""

    users_total: int = 0
    students: int = 0
    parents: int = 0
    admins: int = 0
    suspended: int = 0
    mfa_enrolled: int = 0
    active_subscriptions: int = 0
    plans: int = 0
    model_profiles: int = 0
    tokens_last_30d: int = 0
    cost_last_30d_usd: float = 0.0
    smtp_configured: bool = False
    smtp_reachable: bool = False
    grading_mode: str = ""


class AuditEntry(BaseModel):
    """One audit row as returned to the console."""

    id: str
    occurred_at: datetime
    actor_id: str | None = None
    actor_label: str
    action: str
    target_type: str = ""
    target_id: str = ""
    target_label: str = ""
    detail: dict[str, Any] = Field(default_factory=dict)
    success: bool = True
