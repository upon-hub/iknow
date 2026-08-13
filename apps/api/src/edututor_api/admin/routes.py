"""Administration API.

Mounted under ``/admin/api``. Every route depends on ``current_admin`` (role +
active account + second factor), every mutation writes an audit row, and every
listing masks contact details.

The surface is grouped as: overview, users, credentials, subscriptions & plans,
model profiles & routing, SMTP, usage, audit.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from edututor_api.admin import audit, service
from edututor_api.admin.dependency import client_ip, current_admin
from edututor_api.admin.models import (
    AdminOverview,
    AdminSetPasswordBody,
    AdminUserCreate,
    AdminUserCreateResponse,
    AdminUserDetail,
    AdminUserSummary,
    AdminUserUpdate,
    AuditEntry,
    ModelAssignmentBody,
    RevealedContact,
    RevealRequest,
    SmtpSettingsBody,
    SmtpStatusResponse,
    SmtpTestBody,
)
from edututor_api.admin.service import AdminOperationError
from edututor_api.auth.models import UserResponse
from edututor_api.models.domain.administration import (
    ModelProfile,
    ModelProfileWrite,
    QuotaState,
    Subscription,
    SubscriptionPlan,
    SubscriptionPlanWrite,
    SubscriptionWrite,
    UsageReport,
)
from edututor_api.security.ratelimit import admin_write_limiter
from edututor_api.services import runtime_config, subscriptions, token_usage

router = APIRouter(prefix="/admin/api", tags=["admin"])

# Reported on the overview card; set by main.py once the provider is chosen.
grading_mode_label = "unknown"


def _guard_write(actor: UserResponse) -> None:
    """Cheap ceiling on automated writes, per admin."""

    decision = admin_write_limiter.check(f"admin:{actor.id}")
    if not decision.allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "too many administrative changes in a short window; slow down",
            headers={"Retry-After": str(decision.retry_after_seconds)},
        )


def _not_found(exc: LookupError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))


def _refused(exc: AdminOperationError) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


# --- overview ----------------------------------------------------------------


@router.get("/overview", response_model=AdminOverview)
async def overview(admin: UserResponse = Depends(current_admin)) -> AdminOverview:  # noqa: B008
    return await service.build_overview(grading_mode=grading_mode_label)


# --- users -------------------------------------------------------------------


@router.get("/users", response_model=list[AdminUserSummary])
async def list_users(
    role: str | None = None,
    account_status: str | None = None,
    q: str | None = None,
    limit: int = 100,
    offset: int = 0,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> list[AdminUserSummary]:
    """Masked user list. Filter by role, status, or a name/email substring."""

    return await service.list_users(
        role=role, status=account_status, query=q, limit=min(limit, 500), offset=offset
    )


@router.get("/users/{user_id}", response_model=AdminUserDetail)
async def user_detail(
    user_id: str,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> AdminUserDetail:
    try:
        return await service.get_user_detail(user_id)
    except LookupError as exc:
        raise _not_found(exc) from exc


@router.post("/users", response_model=AdminUserCreateResponse, status_code=201)
async def create_user(
    body: AdminUserCreate,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> AdminUserCreateResponse:
    """Create an account.

    When SMTP is live the credential is mailed and never returned; otherwise it
    comes back once so the operator can hand it over out of band.
    """

    _guard_write(admin)
    try:
        summary, password = await service.create_user(body)
    except AdminOperationError as exc:
        raise _refused(exc) from exc

    invite_sent = False
    if body.send_invite:
        invite_sent = await _send_invite(str(body.email), body.name, password)

    await audit.record(
        audit.AuditAction.USER_CREATED,
        actor=admin,
        target_type="user",
        target_id=summary.id,
        target_label=summary.email_masked,
        detail={"role": body.role.value, "invite_sent": invite_sent},
        client_ip=client_ip(request),
    )
    return AdminUserCreateResponse(
        user=summary,
        generated_password=None if invite_sent else password,
        invite_sent=invite_sent,
    )


async def _send_invite(email: str, name: str, password: str) -> bool:
    """Mail the initial credential. False when mail is unavailable."""

    import logging

    from edututor_api.services.email import send_transactional_email

    try:
        await send_transactional_email(
            to_addr=email,
            subject="Your iKnow account",
            text_body=(
                f"Hi {name},\n\nAn iKnow account has been created for you.\n\n"
                f"Temporary password: {password}\n\n"
                "Please sign in and change it straight away.\n"
            ),
            html_body=(
                f"<p>Hi {name},</p><p>An iKnow account has been created for you.</p>"
                f"<p>Temporary password: <b style='font-family:monospace'>{password}</b></p>"
                "<p>Please sign in and change it straight away.</p>"
            ),
        )
        return True
    except Exception as exc:  # noqa: BLE001 — fall back to showing it once
        logging.getLogger("iknow.admin").warning("invite email not sent: %s", exc)
        return False


@router.patch("/users/{user_id}", response_model=AdminUserSummary)
async def update_user(
    user_id: str,
    body: AdminUserUpdate,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> AdminUserSummary:
    _guard_write(admin)
    try:
        summary = await service.update_user(admin, user_id, body)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except AdminOperationError as exc:
        raise _refused(exc) from exc

    changed = body.model_dump(exclude_none=True)
    action = audit.AuditAction.USER_UPDATED
    if "role" in changed:
        action = audit.AuditAction.USER_ROLE_CHANGED
    elif "status" in changed:
        action = audit.AuditAction.USER_STATUS_CHANGED
    await audit.record(
        action,
        actor=admin,
        target_type="user",
        target_id=user_id,
        target_label=summary.email_masked,
        detail={"fields": sorted(changed)},
        client_ip=client_ip(request),
    )
    return summary


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> dict[str, str]:
    """Erase a user and their personal records (privacy-request path)."""

    _guard_write(admin)
    try:
        summary = await service.get_user_detail(user_id)
        await service.delete_user(admin, user_id)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except AdminOperationError as exc:
        raise _refused(exc) from exc
    await audit.record(
        audit.AuditAction.USER_DELETED,
        actor=admin,
        target_type="user",
        target_id=user_id,
        target_label=summary.email_masked,
        client_ip=client_ip(request),
    )
    return {"status": "deleted", "user_id": user_id}


@router.post("/users/{user_id}/reveal", response_model=RevealedContact)
async def reveal_contact(
    user_id: str,
    body: RevealRequest,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> RevealedContact:
    """Return a user's real email and name. Requires a reason; always audited."""

    try:
        email, name = await service.reveal_contact(user_id)
    except LookupError as exc:
        raise _not_found(exc) from exc
    await audit.record(
        audit.AuditAction.USER_PII_REVEALED,
        actor=admin,
        target_type="user",
        target_id=user_id,
        target_label="(revealed)",
        detail={"reason": body.reason},
        client_ip=client_ip(request),
    )
    return RevealedContact(user_id=user_id, email=email, name=name, reason=body.reason)


# --- credentials -------------------------------------------------------------


@router.post("/users/{user_id}/password")
async def set_user_password(
    user_id: str,
    body: AdminSetPasswordBody,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> dict[str, Any]:
    """Set a password directly, or send the user a reset email instead.

    Mailing a reset link is preferred: the admin never learns the credential.
    """

    _guard_write(admin)
    if body.send_reset_email:
        from edututor_api.auth.service import get_user_by_id, request_password_reset

        user = await get_user_by_id(user_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        result = await request_password_reset(str(user.email))
        await audit.record(
            audit.AuditAction.PASSWORD_RESET_ISSUED,
            actor=admin,
            target_type="user",
            target_id=user_id,
            detail={"delivered": result.delivered},
            client_ip=client_ip(request),
        )
        return {"status": "reset_email_requested", "delivered": result.delivered}

    password = body.new_password or service.generate_password()
    try:
        await service.set_password(user_id, password)
    except LookupError as exc:
        raise _not_found(exc) from exc
    await audit.record(
        audit.AuditAction.PASSWORD_SET_BY_ADMIN,
        actor=admin,
        target_type="user",
        target_id=user_id,
        client_ip=client_ip(request),
    )
    return {
        "status": "password_set",
        # Returned only when the admin did not supply one, so it can be handed over.
        "generated_password": None if body.new_password else password,
    }


@router.delete("/users/{user_id}/mfa")
async def reset_user_mfa(
    user_id: str,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> dict[str, str]:
    """Clear a user's second factor — the lost-phone path. Re-enrolment is theirs."""

    _guard_write(admin)
    from edututor_api.auth.mfa_service import disable_mfa

    await disable_mfa(user_id)
    await audit.record(
        audit.AuditAction.MFA_RESET_BY_ADMIN,
        actor=admin,
        target_type="user",
        target_id=user_id,
        client_ip=client_ip(request),
    )
    return {"status": "mfa_reset", "user_id": user_id}


# --- subscriptions & plans ---------------------------------------------------


@router.get("/plans", response_model=list[SubscriptionPlan])
async def list_plans(
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> list[SubscriptionPlan]:
    return await subscriptions.list_plans()


@router.post("/plans", response_model=SubscriptionPlan, status_code=201)
async def create_plan(
    body: SubscriptionPlanWrite,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> SubscriptionPlan:
    _guard_write(admin)
    plan = await subscriptions.create_plan(body)
    await audit.record(
        audit.AuditAction.PLAN_CREATED,
        actor=admin,
        target_type="plan",
        target_id=plan.id,
        target_label=plan.name,
        client_ip=client_ip(request),
    )
    return plan


@router.put("/plans/{plan_id}", response_model=SubscriptionPlan)
async def update_plan(
    plan_id: str,
    body: SubscriptionPlanWrite,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> SubscriptionPlan:
    _guard_write(admin)
    try:
        plan = await subscriptions.update_plan(plan_id, body)
    except LookupError as exc:
        raise _not_found(exc) from exc
    await audit.record(
        audit.AuditAction.PLAN_UPDATED,
        actor=admin,
        target_type="plan",
        target_id=plan_id,
        target_label=plan.name,
        client_ip=client_ip(request),
    )
    return plan


@router.delete("/plans/{plan_id}")
async def delete_plan(
    plan_id: str,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> dict[str, str]:
    _guard_write(admin)
    try:
        await subscriptions.delete_plan(plan_id)
    except LookupError as exc:
        raise _not_found(exc) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    await audit.record(
        audit.AuditAction.PLAN_DELETED,
        actor=admin,
        target_type="plan",
        target_id=plan_id,
        client_ip=client_ip(request),
    )
    return {"status": "deleted", "plan_id": plan_id}


@router.get("/subscriptions", response_model=list[Subscription])
async def list_subscriptions(
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> list[Subscription]:
    return await subscriptions.list_subscriptions()


@router.put("/users/{user_id}/subscription", response_model=Subscription)
async def set_subscription(
    user_id: str,
    body: SubscriptionWrite,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> Subscription:
    _guard_write(admin)
    try:
        subscription = await subscriptions.set_subscription(user_id, body)
    except LookupError as exc:
        raise _not_found(exc) from exc
    await audit.record(
        audit.AuditAction.SUBSCRIPTION_CHANGED,
        actor=admin,
        target_type="user",
        target_id=user_id,
        detail={"plan_id": body.plan_id, "status": body.status.value},
        client_ip=client_ip(request),
    )
    return subscription


@router.delete("/users/{user_id}/subscription", response_model=Subscription)
async def cancel_subscription(
    user_id: str,
    request: Request,
    immediately: bool = False,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> Subscription:
    _guard_write(admin)
    try:
        subscription = await subscriptions.cancel_subscription(user_id, immediately=immediately)
    except LookupError as exc:
        raise _not_found(exc) from exc
    await audit.record(
        audit.AuditAction.SUBSCRIPTION_CANCELLED,
        actor=admin,
        target_type="user",
        target_id=user_id,
        detail={"immediately": immediately},
        client_ip=client_ip(request),
    )
    return subscription


@router.get("/users/{user_id}/quota", response_model=QuotaState)
async def user_quota(
    user_id: str,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> QuotaState:
    return await token_usage.quota_state(user_id)


# --- model profiles & routing ------------------------------------------------


@router.get("/models", response_model=list[ModelProfile])
async def list_model_profiles(
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> list[ModelProfile]:
    return await runtime_config.list_model_profiles()


@router.post("/models", response_model=ModelProfile, status_code=201)
async def create_model_profile(
    body: ModelProfileWrite,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> ModelProfile:
    _guard_write(admin)
    profile = await runtime_config.create_model_profile(body)
    await audit.record(
        audit.AuditAction.MODEL_PROFILE_CREATED,
        actor=admin,
        target_type="model_profile",
        target_id=profile.id,
        target_label=profile.name,
        detail={"provider": profile.provider.value, "chat": profile.model_chat},
        client_ip=client_ip(request),
    )
    return profile


@router.get("/models/assignments")
async def model_assignments(
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> dict[str, Any]:
    return await runtime_config.model_assignment_overview()


@router.put("/models/assignments")
async def assign_model(
    body: ModelAssignmentBody,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> dict[str, Any]:
    """Bind a model profile to the global default, a plan, or a single user."""

    _guard_write(admin)
    if (
        body.profile_id is not None
        and await runtime_config.get_model_profile(body.profile_id) is None
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "model profile not found")
    await runtime_config.set_model_assignment(
        body.scope, body.scope_id, body.profile_id, updated_by=admin.id
    )
    await audit.record(
        audit.AuditAction.MODEL_ASSIGNED,
        actor=admin,
        target_type=body.scope,
        target_id=body.scope_id,
        detail={"profile_id": body.profile_id},
        client_ip=client_ip(request),
    )
    return {"status": "ok", "scope": body.scope, "scope_id": body.scope_id}


@router.put("/models/{profile_id}", response_model=ModelProfile)
async def update_model_profile(
    profile_id: str,
    body: ModelProfileWrite,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> ModelProfile:
    _guard_write(admin)
    try:
        profile = await runtime_config.update_model_profile(profile_id, body)
    except LookupError as exc:
        raise _not_found(exc) from exc
    await audit.record(
        audit.AuditAction.MODEL_PROFILE_UPDATED,
        actor=admin,
        target_type="model_profile",
        target_id=profile_id,
        target_label=profile.name,
        client_ip=client_ip(request),
    )
    return profile


@router.delete("/models/{profile_id}")
async def delete_model_profile(
    profile_id: str,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> dict[str, str]:
    _guard_write(admin)
    try:
        await runtime_config.delete_model_profile(profile_id)
    except LookupError as exc:
        raise _not_found(exc) from exc
    await audit.record(
        audit.AuditAction.MODEL_PROFILE_DELETED,
        actor=admin,
        target_type="model_profile",
        target_id=profile_id,
        client_ip=client_ip(request),
    )
    return {"status": "deleted", "profile_id": profile_id}


# --- SMTP --------------------------------------------------------------------


@router.get("/smtp", response_model=SmtpStatusResponse)
async def smtp_status(
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> SmtpStatusResponse:
    """Effective relay configuration plus a live reachability probe."""

    import asyncio

    from edututor_api.services.smtp_health import check_smtp_reachable

    view = await runtime_config.smtp_admin_view()
    cfg = await runtime_config.effective_smtp_settings()
    probe = await asyncio.to_thread(check_smtp_reachable, 5.0, cfg)
    return SmtpStatusResponse(
        **view,
        configured=probe.configured,
        reachable=probe.reachable,
        error=probe.error,
    )


@router.put("/smtp", response_model=SmtpStatusResponse)
async def update_smtp(
    body: SmtpSettingsBody,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> SmtpStatusResponse:
    """Persist relay settings. The password is encrypted and never read back."""

    _guard_write(admin)
    changes = body.model_dump(exclude_unset=True)
    for field, key in (
        ("host", "smtp.host"),
        ("port", "smtp.port"),
        ("tls", "smtp.tls"),
        ("user", "smtp.user"),
        ("password", "smtp.password"),
        ("from_address", "smtp.from"),
    ):
        if field not in changes:
            continue
        value = changes[field]
        if isinstance(value, bool):
            value = "true" if value else "false"
        elif value is not None:
            value = str(value)
        await runtime_config.set_setting(key, value, updated_by=admin.id)

    await audit.record(
        audit.AuditAction.SMTP_UPDATED,
        actor=admin,
        target_type="smtp",
        target_id="relay",
        detail={"fields": sorted(changes)},
        client_ip=client_ip(request),
    )
    return await smtp_status(admin)


@router.post("/smtp/test")
async def send_smtp_test(
    body: SmtpTestBody,
    request: Request,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> dict[str, Any]:
    """Send a real message so the relay is proven before a digest depends on it."""

    _guard_write(admin)
    from edututor_api.services.email import send_transactional_email

    sent, error = True, None
    try:
        await send_transactional_email(
            to_addr=str(body.to_address),
            subject="iKnow SMTP test",
            text_body="This is a test message from the iKnow admin console. "
            "If it arrived, the relay is configured correctly.",
            html_body="<p>This is a test message from the iKnow admin console. "
            "If it arrived, the relay is configured correctly.</p>",
        )
    except Exception as exc:  # noqa: BLE001 — the point is to report the failure
        sent, error = False, str(exc)

    await audit.record(
        audit.AuditAction.SMTP_TEST_SENT,
        actor=admin,
        target_type="smtp",
        target_id="relay",
        detail={"error": error},
        client_ip=client_ip(request),
        success=sent,
    )
    return {"sent": sent, "error": error}


# --- usage -------------------------------------------------------------------


@router.get("/usage", response_model=UsageReport)
async def usage_report(
    days: int = 30,
    limit: int = 50,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> UsageReport:
    """AI token spend overall and broken down by user, model, surface and day."""

    until = datetime.now(UTC)
    since = until - timedelta(days=max(1, min(days, 365)))
    return await token_usage.build_usage_report(
        since=since, until=until, limit=min(limit, 200)
    )


@router.get("/users/{user_id}/usage")
async def user_usage(
    user_id: str,
    days: int = 30,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> dict[str, Any]:
    until = datetime.now(UTC)
    since = until - timedelta(days=max(1, min(days, 365)))
    totals = await token_usage.usage_for_user(user_id, since=since, until=until)
    return {
        "user_id": user_id,
        "since": since.isoformat(),
        "until": until.isoformat(),
        "totals": totals.model_dump(mode="json"),
    }


# --- audit -------------------------------------------------------------------


@router.get("/audit", response_model=list[AuditEntry])
async def audit_log(
    limit: int = 100,
    offset: int = 0,
    action: str | None = None,
    actor_id: str | None = None,
    admin: UserResponse = Depends(current_admin),  # noqa: B008
) -> list[AuditEntry]:
    entries = await audit.list_entries(
        limit=min(limit, 500), offset=offset, action=action, actor_id=actor_id
    )
    return [AuditEntry(**entry) for entry in entries]
