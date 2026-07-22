"""API integration tests for the production iKnow app.

Drives a full session through the HTTP layer with the offline heuristic grader,
and checks the parent rollup stays score-free. Uses a temp data dir so tests
do not touch real event data.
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


def test_health_reports_production_status(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["grading"] == "heuristic"


def test_landing_page_is_production_ui(client: TestClient) -> None:
    html = client.get("/").text
    assert "iKnow" in html
    # No demo-specific language should remain.
    assert "Demo-safe" not in html
    assert "demo.student" not in html
    assert "Student coach" not in html
    assert "Parent profile" not in html
    assert "Offline demo" not in html


def test_static_pages_are_served(client: TestClient) -> None:
    for path in ["/auth", "/practice", "/parent-dashboard"]:
        # These require auth except /auth; just check static mount exists.
        if path == "/auth":
            assert client.get(path).status_code == 200
        else:
            assert client.get(path).status_code in {200, 307, 401, 403}


def test_full_session_flow_and_grading_is_answer_responsive(client: TestClient) -> None:
    _register_student(client)
    start = client.post("/api/session", json={}).json()
    sid = start["session_id"]
    assert start["phase"] == "anchor"
    assert "sample_answers" not in start

    # Strong answer should grade at least Achieved.
    strong_answer = "v = f λ = 2 × 3 = 6 m/s."
    strong = client.post(
        f"/api/session/{sid}/turn", json={"answer": strong_answer}
    ).json()
    assert strong["band"] in {"A", "M", "E"}
    assert strong["next_phase"] == "standard_practice"
    assert strong["mastery"]["parent"]["attempts"] == 1

    # Weak explanation -> Not Achieved (heuristic catches the wrong-physics tells).
    weak = client.post(
        f"/api/session/{sid}/turn", json={"answer": "I think it bends because the water is heavier."}
    ).json()
    assert weak["band"] == "N"

    # Transfer phase, then session completes.
    final = client.post(
        f"/api/session/{sid}/turn", json={"answer": "Two mirrors at 45 degrees reflect light down and then out horizontally, keeping the image upright."}
    ).json()
    assert final["done"] is True
    assert final["next_question"] is None
    assert final["mastery"]["parent"]["attempts"] == 3


def test_parent_rollup_is_score_free(client: TestClient) -> None:
    student = _register_student(client)
    student_id = student["id"]
    start = client.post("/api/session", json={}).json()
    sid = start["session_id"]
    client.post(f"/api/session/{sid}/turn", json={"answer": "v = f λ = 2 × 3 = 6 m/s."})

    _register_parent(client)
    rollup = client.get(f"/api/parent/{student_id}").json()
    assert rollup["student_id"] == student_id
    assert rollup["total_sessions"] == 1
    assert len(rollup["concepts"]) == 1
    assert "score" not in str(rollup)


def test_turn_payload_keeps_raw_score_out_of_parent_view(client: TestClient) -> None:
    _register_student(client)
    start = client.post("/api/session", json={}).json()
    sid = start["session_id"]
    turn = client.post(
        f"/api/session/{sid}/turn", json={"answer": "v = f λ = 2 × 3 = 6 m/s."}
    ).json()
    assert "score" in turn["mastery"]["internal"]
    assert "score" not in turn["mastery"]["parent"]


def test_unauthenticated_session_is_rejected(client: TestClient) -> None:
    client.cookies.clear()
    resp = client.post("/api/session", json={})
    assert resp.status_code == 401


def test_student_cannot_access_parent_routes(client: TestClient) -> None:
    _register_student(client)
    resp = client.get("/api/parent/anyone")
    assert resp.status_code == 403


def test_parent_cannot_start_session(client: TestClient) -> None:
    _register_parent(client)
    resp = client.post("/api/session", json={})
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
