"""Append-only audit log for administrative actions.

Every state change made through the admin surface lands here, along with the
reads that reveal PII. The log is written with masked identifiers so it can be
exported, shipped to an operator's inbox, or pasted into an incident write-up
without becoming a second copy of the user table.

Append-only is enforced by convention and by the absence of any update or delete
path in this module — the same discipline the mastery event store follows.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from edututor_api.auth.models import UserResponse, utcnow
from edututor_api.security.pii import hash_identifier, mask_email
from edututor_api.storage import user_db

_logger = logging.getLogger("iknow.admin.audit")


class AuditAction(StrEnum):
    """Actions worth a permanent record."""

    USER_CREATED = "user.created"
    USER_UPDATED = "user.updated"
    USER_ROLE_CHANGED = "user.role_changed"
    USER_STATUS_CHANGED = "user.status_changed"
    USER_DELETED = "user.deleted"
    USER_PII_REVEALED = "user.pii_revealed"
    PASSWORD_RESET_ISSUED = "password.reset_issued"
    PASSWORD_SET_BY_ADMIN = "password.set_by_admin"
    MFA_ENABLED = "mfa.enabled"
    MFA_DISABLED = "mfa.disabled"
    MFA_RESET_BY_ADMIN = "mfa.reset_by_admin"
    SMTP_UPDATED = "smtp.updated"
    SMTP_TEST_SENT = "smtp.test_sent"
    PLAN_CREATED = "plan.created"
    PLAN_UPDATED = "plan.updated"
    PLAN_DELETED = "plan.deleted"
    SUBSCRIPTION_CHANGED = "subscription.changed"
    SUBSCRIPTION_CANCELLED = "subscription.cancelled"
    MODEL_PROFILE_CREATED = "model_profile.created"
    MODEL_PROFILE_UPDATED = "model_profile.updated"
    MODEL_PROFILE_DELETED = "model_profile.deleted"
    MODEL_ASSIGNED = "model.assigned"
    ADMIN_LOGIN_DENIED = "admin.login_denied"


async def record(
    action: AuditAction,
    *,
    actor: UserResponse | None,
    target_type: str = "",
    target_id: str = "",
    target_label: str = "",
    detail: dict[str, Any] | None = None,
    client_ip: str | None = None,
    success: bool = True,
) -> None:
    """Write one audit row. Never raises — a failed audit must not undo the work
    that was already committed, but it is logged loudly."""

    try:
        async with user_db.connect() as db:
            await db.execute(
                """
                INSERT INTO admin_audit_log (
                    id, occurred_at, actor_id, actor_label, action, target_type,
                    target_id, target_label, detail, client_hash, success
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    f"aud_{uuid4().hex[:16]}",
                    utcnow().isoformat(),
                    actor.id if actor else None,
                    mask_email(str(actor.email)) if actor else "system",
                    action.value,
                    target_type,
                    target_id,
                    target_label,
                    json.dumps(_scrub(detail or {}), default=str),
                    hash_identifier(client_ip),
                    int(success),
                ),
            )
            await db.commit()
    except Exception as exc:  # noqa: BLE001 — auditing must not break the action
        _logger.error("audit row not written for %s: %s", action.value, exc)


# Keys whose values must never reach the audit table, whatever a caller passes.
_FORBIDDEN_KEYS = frozenset(
    {
        "password",
        "new_password",
        "current_password",
        "smtp_password",
        "secret",
        "token",
        "reset_token",
        "recovery_codes",
        "code",
        "answer",
    }
)


def _scrub(detail: dict[str, Any]) -> dict[str, Any]:
    """Drop secrets and mask anything that looks like an address."""

    cleaned: dict[str, Any] = {}
    for key, value in detail.items():
        lowered = key.lower()
        if lowered in _FORBIDDEN_KEYS:
            cleaned[key] = "[redacted]"
        elif "email" in lowered and isinstance(value, str):
            cleaned[key] = mask_email(value)
        elif isinstance(value, dict):
            cleaned[key] = _scrub(value)
        else:
            cleaned[key] = value
    return cleaned


async def list_entries(
    *,
    limit: int = 100,
    offset: int = 0,
    action: str | None = None,
    actor_id: str | None = None,
) -> list[dict[str, Any]]:
    """Most recent audit rows first."""

    clauses: list[str] = []
    params: list[Any] = []
    if action:
        clauses.append("action = ?")
        params.append(action)
    if actor_id:
        clauses.append("actor_id = ?")
        params.append(actor_id)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    params.extend([limit, offset])

    async with user_db.connect() as db:
        cur = await db.execute(
            f"SELECT * FROM admin_audit_log{where} ORDER BY occurred_at DESC LIMIT ? OFFSET ?",
            params,
        )
        rows = await cur.fetchall()

    return [
        {
            "id": str(row["id"]),
            "occurred_at": datetime.fromisoformat(str(row["occurred_at"])),
            "actor_id": row["actor_id"],
            "actor_label": str(row["actor_label"]),
            "action": str(row["action"]),
            "target_type": str(row["target_type"]),
            "target_id": str(row["target_id"]),
            "target_label": str(row["target_label"]),
            "detail": _load_detail(str(row["detail"])),
            "success": bool(row["success"]),
        }
        for row in rows
    ]


def _load_detail(raw: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}
