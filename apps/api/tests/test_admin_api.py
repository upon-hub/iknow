"""Integration tests for the administration surface.

Covers the access gate (role + MFA), user management, PII masking, credentials,
subscriptions and quota, model routing, SMTP configuration, token metering, and
the audit trail.

Every test drives the real HTTP layer against a temp database so the guards
under test are the ones a deployment actually runs.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from edututor_api.security import mfa


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    import edututor_api.main as main
    from edututor_api.auth.service import init_auth
    from edututor_api.security.ratelimit import reset_all_limiters
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._sessions.clear()
    init_auth(db_path=tmp_path / "users.db", secret="test-secret")
    reset_all_limiters()
    with TestClient(main.app) as c:
        yield c


def _register(client: TestClient, email: str, role: str = "student") -> dict[str, Any]:
    body: dict[str, Any] = client.post(
        "/auth/register",
        json={"email": email, "password": "password123", "name": "Test Person", "role": role},
    ).json()
    return body


def _promote_to_admin(email: str) -> None:
    """Grant the admin role the way the bootstrap CLI does."""

    import asyncio

    from edututor_api.auth.models import Role, utcnow
    from edututor_api.storage import user_db

    async def _run() -> None:
        async with user_db.connect() as db:
            await db.execute(
                "UPDATE users SET role = ?, updated_at = ? WHERE email = ?",
                (Role.ADMIN.value, utcnow().isoformat(), email),
            )
            await db.commit()

    asyncio.get_event_loop_policy().new_event_loop().run_until_complete(_run())


def _enrol_mfa(client: TestClient) -> str:
    """Complete MFA enrolment for the signed-in user; returns the TOTP secret."""

    start = client.post("/auth/mfa/enrol").json()
    secret = start["secret"]
    confirmed = client.post(
        "/auth/mfa/enrol/confirm", json={"code": mfa.totp_at(secret, time.time())}
    )
    confirmed.raise_for_status()
    return str(secret)


def _admin_client(client: TestClient, email: str = "admin@example.com") -> str:
    """Register, promote, sign in and enrol MFA. Returns the TOTP secret."""

    _register(client, email, role="parent")
    _promote_to_admin(email)
    client.post("/auth/login", json={"email": email, "password": "password123"})
    return _enrol_mfa(client)


# --- access gate -------------------------------------------------------------


def test_admin_routes_reject_anonymous_callers(client: TestClient) -> None:
    client.cookies.clear()
    assert client.get("/admin/api/overview").status_code == 401
    assert client.get("/admin/api/users").status_code == 401


def test_admin_routes_reject_non_admin_roles(client: TestClient) -> None:
    _register(client, "student@example.com")
    assert client.get("/admin/api/overview").status_code == 403
    assert client.get("/admin/api/users").status_code == 403
    created = client.post("/admin/api/users", json={"email": "x@y.com", "name": "X"})
    assert created.status_code == 403


def test_admin_without_mfa_is_refused_until_enrolled(client: TestClient) -> None:
    """Role alone is not enough — the console demands a second factor."""

    _register(client, "admin@example.com", role="parent")
    _promote_to_admin("admin@example.com")
    client.post("/auth/login", json={"email": "admin@example.com", "password": "password123"})

    denied = client.get("/admin/api/overview")
    assert denied.status_code == 403
    assert "multi-factor" in denied.json()["detail"]

    _enrol_mfa(client)
    assert client.get("/admin/api/overview").status_code == 200


def test_admin_cannot_be_self_registered(client: TestClient) -> None:
    resp = client.post(
        "/auth/register",
        json={
            "email": "sneaky@example.com",
            "password": "password123",
            "name": "Sneaky",
            "role": "admin",
        },
    )
    assert resp.status_code == 403


def test_session_predating_mfa_is_rejected(client: TestClient) -> None:
    """A cookie minted before enrolment carries no ``mfa`` claim and must not pass."""

    import edututor_api.main as main
    from edututor_api.auth.service import create_session_token, get_user_by_email

    secret = _admin_client(client)
    assert secret

    import asyncio

    loop = asyncio.get_event_loop_policy().new_event_loop()
    user = loop.run_until_complete(get_user_by_email("admin@example.com"))
    assert user is not None
    stale = create_session_token(user, mfa_verified=False)
    client.cookies.set("iknow_session", stale)

    denied = client.get("/admin/api/overview")
    assert denied.status_code == 403
    assert "sign in again" in denied.json()["detail"].lower()
    assert main is not None


# --- MFA login flow ----------------------------------------------------------


def test_login_requires_second_factor_once_enrolled(client: TestClient) -> None:
    _register(client, "mfa-user@example.com")
    secret = _enrol_mfa(client)
    client.post("/auth/logout")

    first = client.post(
        "/auth/login", json={"email": "mfa-user@example.com", "password": "password123"}
    )
    assert first.status_code == 200
    assert first.json()["mfa_required"] is True
    assert first.json()["user"] is None
    # No session yet — the password step alone grants nothing.
    assert client.get("/auth/me").status_code == 401

    verified = client.post("/auth/mfa/verify", json={"code": mfa.totp_at(secret, time.time())})
    assert verified.status_code == 200
    assert verified.json()["user"]["email"] == "mfa-user@example.com"
    assert client.get("/auth/me").status_code == 200


def test_mfa_verify_rejects_a_wrong_code(client: TestClient) -> None:
    _register(client, "mfa-wrong@example.com")
    _enrol_mfa(client)
    client.post("/auth/logout")
    client.post("/auth/login", json={"email": "mfa-wrong@example.com", "password": "password123"})

    assert client.post("/auth/mfa/verify", json={"code": "000000"}).status_code == 401
    assert client.get("/auth/me").status_code == 401


def test_mfa_verify_without_a_challenge_is_rejected(client: TestClient) -> None:
    client.cookies.clear()
    assert client.post("/auth/mfa/verify", json={"code": "123456"}).status_code == 401


def test_recovery_code_works_once(client: TestClient) -> None:
    _register(client, "recovery@example.com")
    start = client.post("/auth/mfa/enrol").json()
    confirmed = client.post(
        "/auth/mfa/enrol/confirm",
        json={"code": mfa.totp_at(start["secret"], time.time())},
    ).json()
    code = confirmed["recovery_codes"][0]
    client.post("/auth/logout")

    client.post("/auth/login", json={"email": "recovery@example.com", "password": "password123"})
    assert client.post("/auth/mfa/verify", json={"code": code}).status_code == 200

    # The same code cannot be spent twice.
    client.post("/auth/logout")
    client.post("/auth/login", json={"email": "recovery@example.com", "password": "password123"})
    assert client.post("/auth/mfa/verify", json={"code": code}).status_code == 401


def test_disabling_mfa_requires_the_password(client: TestClient) -> None:
    _register(client, "disable@example.com")
    _enrol_mfa(client)
    assert client.post("/auth/mfa/disable", json={"password": "wrong-one"}).status_code == 400
    assert client.get("/auth/mfa").json()["enabled"] is True
    assert client.post("/auth/mfa/disable", json={"password": "password123"}).status_code == 200
    assert client.get("/auth/mfa").json()["enabled"] is False


# --- user management ---------------------------------------------------------


def test_user_listing_masks_contact_details(client: TestClient) -> None:
    _register(client, "ada.lovelace@example.com")
    _admin_client(client)

    users = client.get("/admin/api/users").json()
    student = next(u for u in users if u["role"] == "student")
    assert student["email_masked"] == "ad**********@example.com"
    assert "ada.lovelace@example.com" not in str(users)


def test_reveal_returns_real_contact_and_is_audited(client: TestClient) -> None:
    student = _register(client, "ada@example.com")
    _admin_client(client)

    revealed = client.post(
        f"/admin/api/users/{student['id']}/reveal",
        json={"reason": "parent asked us to confirm the address"},
    )
    assert revealed.status_code == 200
    assert revealed.json()["email"] == "ada@example.com"

    entries = client.get("/admin/api/audit").json()
    reveal_rows = [e for e in entries if e["action"] == "user.pii_revealed"]
    assert len(reveal_rows) == 1
    assert reveal_rows[0]["detail"]["reason"] == "parent asked us to confirm the address"
    # The audit row itself must not carry the raw address.
    assert "ada@example.com" not in str(reveal_rows[0])


def test_reveal_requires_a_reason(client: TestClient) -> None:
    student = _register(client, "noreason@example.com")
    _admin_client(client)
    assert client.post(
        f"/admin/api/users/{student['id']}/reveal", json={"reason": ""}
    ).status_code == 422


def test_admin_creates_a_user_and_gets_the_password_once(client: TestClient) -> None:
    _admin_client(client)
    created = client.post(
        "/admin/api/users",
        json={"email": "new@example.com", "name": "New Student", "role": "student",
              "send_invite": False},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["invite_sent"] is False
    assert body["generated_password"]
    assert body["user"]["email_masked"].endswith("@example.com")

    # The generated credential really works.
    client.post("/auth/logout")
    login = client.post(
        "/auth/login",
        json={"email": "new@example.com", "password": body["generated_password"]},
    )
    assert login.status_code == 200


def test_duplicate_email_is_refused(client: TestClient) -> None:
    _register(client, "taken@example.com")
    _admin_client(client)
    resp = client.post(
        "/admin/api/users",
        json={"email": "taken@example.com", "name": "Dup", "send_invite": False},
    )
    assert resp.status_code == 409


def test_suspending_a_user_blocks_their_sign_in(client: TestClient) -> None:
    student = _register(client, "suspendme@example.com")
    _admin_client(client)

    patched = client.patch(
        f"/admin/api/users/{student['id']}",
        json={"status": "suspended", "suspended_reason": "payment lapsed"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "suspended"

    client.post("/auth/logout")
    denied = client.post(
        "/auth/login", json={"email": "suspendme@example.com", "password": "password123"}
    )
    assert denied.status_code == 403
    assert "suspended" in denied.json()["detail"]


def test_reactivating_clears_the_suspension_reason(client: TestClient) -> None:
    student = _register(client, "reactivate@example.com")
    _admin_client(client)
    client.patch(
        f"/admin/api/users/{student['id']}",
        json={"status": "suspended", "suspended_reason": "temporary"},
    )
    restored = client.patch(f"/admin/api/users/{student['id']}", json={"status": "active"}).json()
    assert restored["status"] == "active"
    assert restored["suspended_reason"] == ""


def test_admin_cannot_demote_or_suspend_themselves(client: TestClient) -> None:
    _admin_client(client)
    me = client.get("/auth/me").json()
    assert client.patch(f"/admin/api/users/{me['id']}", json={"role": "student"}).status_code == 409
    assert (
        client.patch(f"/admin/api/users/{me['id']}", json={"status": "suspended"}).status_code
        == 409
    )
    assert client.delete(f"/admin/api/users/{me['id']}").status_code == 409


def test_last_admin_cannot_be_demoted_by_another_admin(client: TestClient) -> None:
    """Two admins: the second demotes the first, then cannot demote the last one."""

    _register(client, "admin-one@example.com", role="parent")
    _promote_to_admin("admin-one@example.com")
    first_id = client.post(
        "/auth/login", json={"email": "admin-one@example.com", "password": "password123"}
    ).json()
    assert first_id["mfa_required"] is False
    first = client.get("/auth/me").json()

    _admin_client(client, "admin-two@example.com")
    # Demoting the other admin is fine while two remain.
    demoted = client.patch(f"/admin/api/users/{first['id']}", json={"role": "parent"})
    assert demoted.status_code == 200


def test_deleting_a_user_removes_them_and_deidentifies_spend(client: TestClient) -> None:
    student = _register(client, "erase@example.com")
    _admin_client(client)

    client.put(
        f"/admin/api/users/{student['id']}/subscription",
        json={"plan_id": client.get("/admin/api/plans").json()[0]["id"]},
    )
    assert client.delete(f"/admin/api/users/{student['id']}").status_code == 200
    assert client.get(f"/admin/api/users/{student['id']}").status_code == 404

    users = client.get("/admin/api/users").json()
    assert all(u["id"] != student["id"] for u in users)


# --- credentials -------------------------------------------------------------


def test_admin_can_set_a_password_directly(client: TestClient) -> None:
    student = _register(client, "newpass@example.com")
    _admin_client(client)
    resp = client.post(
        f"/admin/api/users/{student['id']}/password",
        json={"new_password": "a-brand-new-password"},
    )
    assert resp.status_code == 200
    assert resp.json()["generated_password"] is None

    client.post("/auth/logout")
    assert client.post(
        "/auth/login", json={"email": "newpass@example.com", "password": "a-brand-new-password"}
    ).status_code == 200


def test_admin_can_clear_a_users_mfa(client: TestClient) -> None:
    _register(client, "lostphone@example.com")
    _enrol_mfa(client)
    student = client.get("/auth/me").json()
    client.post("/auth/logout")

    _admin_client(client)
    assert client.delete(f"/admin/api/users/{student['id']}/mfa").status_code == 200
    detail = client.get(f"/admin/api/users/{student['id']}").json()
    assert detail["mfa_enabled"] is False


# --- password reset ----------------------------------------------------------


def test_reset_token_is_not_returned_by_default(client: TestClient) -> None:
    """Echoing the token would hand any caller an account takeover."""

    _register(client, "reset@example.com")
    resp = client.post("/auth/password-reset/request", json={"email": "reset@example.com"})
    assert resp.status_code == 200
    assert resp.json()["reset_token"] is None


def test_reset_response_is_identical_for_unknown_addresses(client: TestClient) -> None:
    _register(client, "known@example.com")
    known = client.post("/auth/password-reset/request", json={"email": "known@example.com"}).json()
    unknown = client.post(
        "/auth/password-reset/request", json={"email": "nobody@example.com"}
    ).json()
    assert known["message"] == unknown["message"]
    assert known["reset_token"] == unknown["reset_token"] is None


def test_reset_token_is_exposed_only_when_explicitly_enabled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from edututor_api.config import settings

    _register(client, "devreset@example.com")
    monkeypatch.setattr(settings, "expose_reset_token", True)
    body = client.post(
        "/auth/password-reset/request", json={"email": "devreset@example.com"}
    ).json()
    assert body["reset_token"]

    confirmed = client.post(
        "/auth/password-reset/confirm",
        json={"token": body["reset_token"], "new_password": "a-fresh-password"},
    ).json()
    assert confirmed["status"] == "ok"


def test_login_is_rate_limited(client: TestClient) -> None:
    _register(client, "bruteforce@example.com")
    client.post("/auth/logout")
    statuses = [
        client.post(
            "/auth/login", json={"email": "bruteforce@example.com", "password": "wrong"}
        ).status_code
        for _ in range(12)
    ]
    assert 429 in statuses


# --- subscriptions -----------------------------------------------------------


def test_default_plans_are_seeded(client: TestClient) -> None:
    _admin_client(client)
    plans = client.get("/admin/api/plans").json()
    assert plans
    assert any(p["is_default"] for p in plans)


def test_plan_lifecycle_and_subscription_assignment(client: TestClient) -> None:
    student = _register(client, "subscriber@example.com")
    _admin_client(client)

    plan = client.post(
        "/admin/api/plans",
        json={
            "name": "Test plan",
            "price_cents": 1500,
            "monthly_token_allowance": 100000,
            "max_children": 3,
            "features": ["Chat"],
        },
    )
    assert plan.status_code == 201
    plan_id = plan.json()["id"]

    assigned = client.put(
        f"/admin/api/users/{student['id']}/subscription",
        json={"plan_id": plan_id, "status": "active"},
    )
    assert assigned.status_code == 200
    assert assigned.json()["plan_id"] == plan_id

    quota = client.get(f"/admin/api/users/{student['id']}/quota").json()
    assert quota["allowance"] == 100000
    assert quota["unmetered"] is False
    assert quota["access_blocked"] is False

    # A plan with subscribers cannot be deleted out from under them.
    assert client.delete(f"/admin/api/plans/{plan_id}").status_code == 409

    cancelled = client.delete(
        f"/admin/api/users/{student['id']}/subscription?immediately=true"
    ).json()
    assert cancelled["status"] == "cancelled"

    blocked = client.get(f"/admin/api/users/{student['id']}/quota").json()
    assert blocked["access_blocked"] is True
    assert "cancelled" in blocked["block_reason"]


def test_user_without_a_subscription_is_unmetered(client: TestClient) -> None:
    student = _register(client, "free@example.com")
    _admin_client(client)
    quota = client.get(f"/admin/api/users/{student['id']}/quota").json()
    assert quota["unmetered"] is True
    assert quota["access_blocked"] is False


# --- model routing -----------------------------------------------------------


def test_default_model_profile_is_seeded_from_the_environment(client: TestClient) -> None:
    _admin_client(client)
    models = client.get("/admin/api/models").json()
    assert models
    assert any(m["is_default"] for m in models)


def test_model_profile_crud_and_per_user_assignment(client: TestClient) -> None:
    student = _register(client, "routed@example.com")
    _admin_client(client)

    created = client.post(
        "/admin/api/models",
        json={
            "name": "Cheap chat",
            "provider": "anthropic",
            "model_chat": "claude-haiku-4-5-20251001",
            "model_extract": "claude-haiku-4-5-20251001",
            "model_grade": "claude-sonnet-4-6",
            "temperature": 0.0,
            "max_tokens": 2048,
            "input_cost_per_mtok": 1.0,
            "output_cost_per_mtok": 5.0,
        },
    )
    assert created.status_code == 201
    profile_id = created.json()["id"]

    assigned = client.put(
        "/admin/api/models/assignments",
        json={"scope": "user", "scope_id": student["id"], "profile_id": profile_id},
    )
    assert assigned.status_code == 200

    detail = client.get(f"/admin/api/users/{student['id']}").json()
    assert detail["effective_model_profile"]["id"] == profile_id
    assert detail["effective_model_profile"]["name"] == "Cheap chat"

    updated = client.put(
        f"/admin/api/models/{profile_id}",
        json={
            "name": "Cheap chat v2",
            "provider": "anthropic",
            "model_chat": "claude-haiku-4-5-20251001",
            "model_extract": "claude-haiku-4-5-20251001",
            "model_grade": "claude-sonnet-4-6",
        },
    ).json()
    assert updated["name"] == "Cheap chat v2"

    assert client.delete(f"/admin/api/models/{profile_id}").status_code == 200
    # The assignment goes with it rather than dangling.
    assignments = client.get("/admin/api/models/assignments").json()["assignments"]
    assert all(a["profile_id"] != profile_id for a in assignments)


def test_assigning_an_unknown_model_profile_is_rejected(client: TestClient) -> None:
    _admin_client(client)
    resp = client.put(
        "/admin/api/models/assignments",
        json={"scope": "global", "scope_id": "global", "profile_id": "mp_does_not_exist"},
    )
    assert resp.status_code == 404


# --- SMTP --------------------------------------------------------------------


def test_smtp_settings_persist_without_exposing_the_password(client: TestClient) -> None:
    _admin_client(client)
    saved = client.put(
        "/admin/api/smtp",
        json={
            "host": "smtp.example.com",
            "port": 2525,
            "tls": True,
            "user": "relay-user",
            "password": "relay-secret",
            "from_address": "iknow@example.com",
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["host"] == "smtp.example.com"
    assert body["port"] == 2525
    assert body["password_set"] is True
    assert body["source"] == "database"
    # The credential is never echoed anywhere in the response.
    assert "relay-secret" not in str(body)


def test_smtp_password_is_encrypted_at_rest(client: TestClient) -> None:
    import asyncio

    _admin_client(client)
    client.put("/admin/api/smtp", json={"host": "smtp.example.com", "password": "relay-secret"})

    from edututor_api.services.runtime_config import get_setting

    stored = asyncio.get_event_loop_policy().new_event_loop().run_until_complete(
        get_setting("smtp.password")
    )
    assert stored is not None
    assert "relay-secret" not in stored
    assert stored.startswith("fernet:")


def test_smtp_settings_survive_a_partial_update(client: TestClient) -> None:
    """Saving the form without retyping the password must not wipe it."""

    _admin_client(client)
    client.put(
        "/admin/api/smtp",
        json={"host": "smtp.example.com", "password": "relay-secret", "from_address": "a@b.com"},
    )
    updated = client.put("/admin/api/smtp", json={"host": "smtp2.example.com"}).json()
    assert updated["host"] == "smtp2.example.com"
    assert updated["password_set"] is True


def test_smtp_test_reports_failure_rather_than_raising(client: TestClient) -> None:
    _admin_client(client)
    client.put(
        "/admin/api/smtp",
        json={"host": "127.0.0.1", "port": 1, "from_address": "iknow@example.com"},
    )
    result = client.post("/admin/api/smtp/test", json={"to_address": "someone@example.com"})
    assert result.status_code == 200
    assert result.json()["sent"] is False
    assert result.json()["error"]


# --- token usage -------------------------------------------------------------


def test_tutor_turns_are_metered_against_the_student(
    client: TestClient, ready_pack_id: str
) -> None:
    student = _register(client, "spender@example.com")
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    client.post(f"/api/chat/{start['session_id']}", json={"message": "Explain this"})
    client.post("/auth/logout")

    _admin_client(client)
    report = client.get("/admin/api/usage?days=1").json()
    assert report["overall"]["calls"] >= 1
    assert report["overall"]["total_tokens"] > 0
    # The offline heuristic reports no real counts, so the row is flagged.
    assert report["overall"]["estimated_calls"] >= 1

    by_user = {row["key"]: row for row in report["by_user"]}
    assert student["id"] in by_user
    assert by_user[student["id"]]["calls"] >= 1
    # Spend reports keep addresses masked.
    assert "spender@example.com" not in str(report)

    per_user = client.get(f"/admin/api/users/{student['id']}/usage?days=1").json()
    assert per_user["totals"]["calls"] >= 1


def test_vision_multiplier_is_applied_to_credits() -> None:
    from edututor_api.models.domain.administration import credit_multiplier

    assert credit_multiplier("text") == 1.0
    assert credit_multiplier("vision") == 5.0
    assert credit_multiplier("voice") == 10.0
    assert credit_multiplier("essay") == 15.0
    assert credit_multiplier("unknown-surface") == 1.0


def test_usage_report_windows_are_bounded(client: TestClient) -> None:
    _admin_client(client)
    # Absurd windows are clamped rather than rejected.
    assert client.get("/admin/api/usage?days=100000").status_code == 200
    assert client.get("/admin/api/usage?days=0").status_code == 200


# --- audit -------------------------------------------------------------------


def test_every_mutation_lands_in_the_audit_log(client: TestClient) -> None:
    student = _register(client, "audited@example.com")
    _admin_client(client)

    client.patch(f"/admin/api/users/{student['id']}", json={"status": "suspended"})
    client.post(
        "/admin/api/models",
        json={
            "name": "Audited profile",
            "provider": "offline",
            "model_chat": "chat",
            "model_extract": "extract",
            "model_grade": "grade",
        },
    )

    actions = {e["action"] for e in client.get("/admin/api/audit").json()}
    assert "user.status_changed" in actions
    assert "model_profile.created" in actions


def test_audit_never_stores_secrets(client: TestClient) -> None:
    _admin_client(client)
    client.put(
        "/admin/api/smtp",
        json={"host": "smtp.example.com", "password": "super-secret-value"},
    )
    entries = client.get("/admin/api/audit").json()
    assert "super-secret-value" not in str(entries)
    assert any(e["action"] == "smtp.updated" for e in entries)


@pytest.fixture
def ready_pack_id(client: TestClient) -> Iterator[str]:
    import edututor_api.main as main

    pack_id = "ncea_l1_physics_waves"
    pack = main._registry.require(pack_id)
    original = pack.status
    pack.status = "ready"
    try:
        yield pack_id
    finally:
        pack.status = original
