"""API integration test — drives a full session through the HTTP layer with the
offline heuristic grader, and checks the parent rollup stays score-free.

Uses a temp data dir so the test never touches real event data. The auth
system (S1) is wired in: tests register a student + parent and use the session
cookies set by /auth/register.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # Point the store at a temp file and ensure no API key -> heuristic grading.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    import edututor_api.main as main
    from edututor_api.auth.service import init_auth
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._sessions.clear()
    # Point auth DB at a temp file and force a fresh schema init.
    init_auth(db_path=tmp_path / "users.db", secret="test-secret")
    with TestClient(main.app) as c:
        yield c


def _register_student(client: TestClient) -> dict:
    """Register a student and return the user body (cookie auto-set on client)."""
    return client.post(
        "/auth/register",
        json={
            "email": "student@example.com",
            "password": "password123",
            "name": "Test Student",
            "role": "student",
        },
    ).json()


def _register_parent(client: TestClient) -> dict:
    """Register a parent and return the user body (cookie auto-set on client)."""
    return client.post(
        "/auth/register",
        json={
            "email": "parent@example.com",
            "password": "password123",
            "name": "Test Parent",
            "role": "parent",
        },
    ).json()


def _login(client: TestClient, email: str) -> dict:
    return client.post(
        "/auth/login", json={"email": email, "password": "password123"}
    ).json()


def test_health_reports_offline_grading(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["grading"] == "offline-heuristic"


def test_demo_ui_is_2026_profile_shell_not_legacy_dark_demo(client: TestClient) -> None:
    html = client.get("/").text
    assert "2026 learning profile" in html
    assert "Student coach" in html
    assert "Parent profile" in html
    assert "ensureRole(\"student\")" in html
    assert "demo.student@iknow.co.nz" in html
    assert "Demo-safe AI grading" in html
    assert "#0b1020" not in html
    assert "Offline demo grading" not in html


def test_full_session_flow_and_grading_is_answer_responsive(client: TestClient) -> None:
    _register_student(client)
    start = client.post("/api/session", json={"student_id": "student_a"}).json()
    sid = start["session_id"]
    assert start["phase"] == "anchor"

    # Strong answers should grade at least Achieved; weak should be Not Achieved.
    strong = client.post(
        f"/api/session/{sid}/turn", json={"answer": start["sample_answers"]["strong"]}
    ).json()
    assert strong["band"] in {"A", "M", "E"}
    assert strong["next_phase"] == "standard_practice"
    assert strong["mastery"]["parent"]["attempts"] == 1

    # Weak explanation -> Not Achieved (heuristic catches the wrong-physics tells).
    weak = client.post(
        f"/api/session/{sid}/turn", json={"answer": strong["sample_answers"]["weak"]}
    ).json()
    assert weak["band"] == "N"

    # Transfer phase, then session completes.
    final = client.post(
        f"/api/session/{sid}/turn", json={"answer": weak["sample_answers"]["strong"]}
    ).json()
    assert final["done"] is True
    assert final["next_question"] is None
    assert final["mastery"]["parent"]["attempts"] == 3


def test_parent_rollup_is_score_free(client: TestClient) -> None:
    # Start a session as the student, then switch to the parent to view rollup.
    student = _register_student(client)
    student_id = student["id"]
    start = client.post("/api/session", json={"student_id": "student_a"}).json()
    sid = start["session_id"]
    client.post(f"/api/session/{sid}/turn", json={"answer": start["sample_answers"]["strong"]})

    # Switch to the parent account to view the student's rollup.
    _register_parent(client)
    rollup = client.get(f"/api/parent/{student_id}").json()
    assert rollup["student_id"] == student_id
    assert rollup["total_sessions"] == 1
    assert len(rollup["concepts"]) == 1
    # The whole rollup payload must never leak a numeric mastery score.
    assert "score" not in str(rollup)


def test_turn_payload_keeps_raw_score_out_of_parent_view(client: TestClient) -> None:
    _register_student(client)
    start = client.post("/api/session", json={"student_id": "student_a"}).json()
    sid = start["session_id"]
    turn = client.post(
        f"/api/session/{sid}/turn", json={"answer": start["sample_answers"]["strong"]}
    ).json()
    # Score exists for internal use but must not be in the parent sub-object.
    assert "score" in turn["mastery"]["internal"]
    assert "score" not in turn["mastery"]["parent"]


def test_unauthenticated_session_is_rejected(client: TestClient) -> None:
    """Without a session cookie, /api/session must 401."""
    # Use a fresh client with no cookies by clearing them.
    client.cookies.clear()
    resp = client.post("/api/session", json={"student_id": "student_a"})
    assert resp.status_code == 401


def test_student_cannot_access_parent_routes(client: TestClient) -> None:
    """A student-role cookie must be forbidden from /api/parent/*."""
    _register_student(client)
    resp = client.get("/api/parent/anyone")
    assert resp.status_code == 403


def test_auth_me_returns_current_user(client: TestClient) -> None:
    user = _register_student(client)
    me = client.get("/auth/me").json()
    assert me["id"] == user["id"]
    assert me["email"] == user["email"]
    assert me["role"] == "student"


def test_logout_clears_session(client: TestClient) -> None:
    _register_student(client)
    assert client.get("/auth/me").status_code == 200
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401
