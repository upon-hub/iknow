"""API integration test — drives a full session through the HTTP layer with the
offline heuristic grader, and checks the parent rollup stays score-free.

Uses a temp data dir so the test never touches real event data. The auth
system (S1) is wired in: tests register a student + parent and use the session
cookies set by /auth/register.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    # Point the store at a temp file and ensure no API key -> heuristic grading.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    import edututor_api.main as main
    from edututor_api.auth.service import init_auth
    from edututor_api.storage.chat_store import JsonlChatStore
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._chat_store = JsonlChatStore(tmp_path / "chat_history.jsonl")
    main._sessions.clear()
    # Point auth DB at a temp file and force a fresh schema init.
    init_auth(db_path=tmp_path / "users.db", secret="test-secret")
    with TestClient(main.app) as c:
        yield c


def _register_student(client: TestClient, email: str = "student@example.com") -> dict[str, Any]:
    """Register a student and return the user body (cookie auto-set on client)."""
    body: dict[str, Any] = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "password123",
            "name": "Test Student",
            "role": "student",
        },
    ).json()
    return body


def _register_parent(client: TestClient, email: str = "parent@example.com") -> dict[str, Any]:
    """Register a parent and return the user body (cookie auto-set on client)."""
    body: dict[str, Any] = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "password123",
            "name": "Test Parent",
            "role": "parent",
        },
    ).json()
    return body


def _login(client: TestClient, email: str) -> dict[str, Any]:
    body: dict[str, Any] = client.post(
        "/auth/login", json={"email": email, "password": "password123"}
    ).json()
    return body


def _link_child_with_consent(
    client: TestClient, student_email: str, parent_email: str
) -> dict[str, Any]:
    """Full consent flow: parent requests, student approves, parent re-links.

    Returns the approved link-request body. Leaves the client logged in as the
    parent (the last login in the sequence).
    """
    # Parent requests the link.
    req: dict[str, Any] = client.post(
        "/api/parent/children/link", json={"student_email": student_email}
    ).json()
    assert req["pending"] is True
    request_id = req["request_id"]

    # Student approves.
    _login(client, student_email)
    approved: dict[str, Any] = client.post(
        "/auth/link-requests/respond",
        json={"request_id": request_id, "approve": True},
    ).json()
    assert approved["status"] == "approved"

    # Back to the parent.
    _login(client, parent_email)
    return approved


def test_health_reports_offline_grading(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["grading"] == "offline-heuristic"


def test_ui_is_student_tutor_surface(client: TestClient) -> None:
    html = client.get("/").text
    assert "iKnow" in html
    assert "Subjects" in html
    assert "Send" in html or "send" in html.lower()
    assert "Message iKnow" in html
    assert "Messages" in html
    # No legacy all-in-one demo clutter remains
    assert "A cleaner sign-in flow for students and parents." not in html
    assert "Password reset" not in html
    assert "authActions" not in html


def test_parent_dashboard_page_renders_dashboard_shell(client: TestClient) -> None:
    html = client.get("/parent-dashboard").text
    assert "Weekly learning without exposing the child’s answers." in html
    assert "Child profile editor" in html
    assert "Weekly rollup" in html
    assert "Digest preview" in html


def test_full_session_flow_and_grading_is_answer_responsive(
    client: TestClient, ready_pack_id: str
) -> None:
    _register_student(client)
    start = client.post("/api/session", json={"pack_id": ready_pack_id}).json()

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


def test_parent_rollup_is_score_free(client: TestClient, ready_pack_id: str) -> None:
    # Start a session as the student, then switch to the parent to view rollup.
    student = _register_student(client)
    student_id = student["id"]
    start = client.post("/api/session", json={"pack_id": ready_pack_id}).json()
    sid = start["session_id"]
    client.post(f"/api/session/{sid}/turn", json={"answer": start["sample_answers"]["strong"]})

    # Switch to the parent account and link the student before viewing the rollup.
    _register_parent(client)
    _link_child_with_consent(client, "student@example.com", "parent@example.com")
    rollup = client.get(f"/api/parent/{student_id}").json()
    assert rollup["student_id"] == student_id
    assert rollup["total_sessions"] == 1
    assert len(rollup["concepts"]) == 1
    # The whole rollup payload must never leak a numeric mastery score.
    assert "score" not in str(rollup)


def test_turn_payload_keeps_raw_score_out_of_parent_view(
    client: TestClient, ready_pack_id: str
) -> None:
    _register_student(client)
    start = client.post("/api/session", json={"pack_id": ready_pack_id}).json()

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
    resp = client.post("/api/session", json={})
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


def test_subjects_endpoint_returns_subject_tree(client: TestClient) -> None:
    body = client.get("/api/subjects").json()
    assert "subjects" in body
    # default_pack should be the first pack that passed Phase 2a QC gate.
    assert body["default_pack"] == "ncea_l1_physics_waves"
    subjects = {s["subject"] for s in body["subjects"]}
    assert "physics" in subjects
    assert "science" in subjects
    assert "math" in subjects
    math = next(s for s in body["subjects"] if s["subject"] == "math")
    assert math["label"] == "Math"
    # New hierarchy: subject -> curriculum path -> topic cluster -> packs
    assert any(sys["label"] == "NCEA" for sys in math["systems"])
    ncea = next(sys for sys in math["systems"] if sys["label"] == "NCEA")
    assert any(topic["label"] == "Linear Relationships" for topic in ncea["topics"])
    # Lower-year physics topics are grouped under Science (Year 9-11).
    science = next(s for s in body["subjects"] if s["subject"] == "science")
    assert science["label"] == "Science"
    assert any(
        sys["label"] == "NCEA" and any(t["label"] == "Waves" for t in sys["topics"])
        for sys in science["systems"]
    )
    # Upper-year physics topics remain under Physics (Year 12+).
    physics = next(s for s in body["subjects"] if s["subject"] == "physics")
    assert physics["label"] == "Physics"
    assert any(sys["label"] == "Cambridge" for sys in physics["systems"])


def test_pack_concepts_endpoint_lists_concepts(client: TestClient) -> None:
    body = client.get("/api/packs/ncea_l1_physics_waves/concepts").json()
    assert body["pack_id"] == "ncea_l1_physics_waves"
    assert body["status"] == "ready"
    assert "qc_gate_url" in body
    concepts = {c["concept_id"]: c for c in body["concepts"]}
    assert "wave_energy_transfer" in concepts
    assert "sound_energy" in concepts
    assert "light_energy" in concepts
    assert "wave_energy_dissipation" in concepts
    assert "wave_power" in concepts
    # New Phase 2a fields are exposed even when null.
    assert "standard_code" in concepts["wave_energy_transfer"]
    assert "source_ref" in concepts["wave_energy_transfer"]
    assert "verified_by" in concepts["wave_energy_transfer"]


def test_diagnostic_endpoints_require_student(client: TestClient, ready_pack_id: str) -> None:
    # Unauthenticated must be rejected.
    assert client.get(f"/api/diagnostic/{ready_pack_id}").status_code == 401
    # Parent role must be rejected.
    _register_parent(client)
    assert client.get(f"/api/diagnostic/{ready_pack_id}").status_code == 403


def test_diagnostic_flow_produces_gap_map(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    fetch = client.get(f"/api/diagnostic/{ready_pack_id}").json()
    assert fetch["pack_id"] == ready_pack_id
    assert "wave_energy_transfer" in fetch["questions"]

    # Submit one strong and one weak answer, leave the rest blank.
    answers = {
        "wave_energy_transfer": "Energy transfers through the wave, not matter",
    }
    result = client.post(
        f"/api/diagnostic/{ready_pack_id}", json={"answers": answers}
    ).json()
    assert result["pack_id"] == ready_pack_id
    assert "concept_states" in result
    assert "wave_energy_transfer" in result["concept_states"]
    assert result["next_focus"] is not None
    # Unanswered concepts stay untouched/weak.
    assert any(c in result["untouched_concepts"] for c in fetch["concepts"])
    _register_student(client)
    fetch = client.get("/api/diagnostic/ncea_l1_physics_waves").json()
    assert fetch["pack_id"] == "ncea_l1_physics_waves"
    assert "wave_energy_transfer" in fetch["questions"]

    # Submit one strong and one weak answer, leave the rest blank.
    answers = {
        "wave_energy_transfer": "Energy transfers through the wave, not matter",
    }
    result = client.post(
        "/api/diagnostic/ncea_l1_physics_waves", json={"answers": answers}
    ).json()
    assert result["pack_id"] == "ncea_l1_physics_waves"
    assert "concept_states" in result
    assert "wave_energy_transfer" in result["concept_states"]
    assert result["next_focus"] is not None
    # Unanswered concepts stay untouched/weak.
    assert any(c in result["untouched_concepts"] for c in fetch["concepts"])


def test_diagnostic_assesses_every_concept_not_just_first_three(
    client: TestClient,
    ready_pack_id: str,
) -> None:
    """Regression: submit_diagnostic used to slice pack.concepts[:3], silently
    skipping any concept beyond the third. The real Waves pack has 5 concepts."""
    _register_student(client)
    fetch = client.get(f"/api/diagnostic/{ready_pack_id}").json()
    assert len(fetch["concepts"]) == 5

    result = client.post(f"/api/diagnostic/{ready_pack_id}", json={"answers": {}}).json()
    assert set(result["concept_states"].keys()) == set(fetch["concepts"])
    assert set(result["untouched_concepts"]) == set(fetch["concepts"])
    """Regression: submit_diagnostic used to slice pack.concepts[:3], silently
    skipping any concept beyond the third. The real Waves pack has 5 concepts."""
    _register_student(client)
    fetch = client.get("/api/diagnostic/ncea_l1_physics_waves").json()
    assert len(fetch["concepts"]) == 5

    result = client.post("/api/diagnostic/ncea_l1_physics_waves", json={"answers": {}}).json()
    assert set(result["concept_states"].keys()) == set(fetch["concepts"])
    assert set(result["untouched_concepts"]) == set(fetch["concepts"])


def test_diagnostic_rejects_placeholder_pack(client: TestClient, draft_pack_id: str) -> None:
    _register_student(client)
    resp = client.get(f"/api/diagnostic/{draft_pack_id}")
    assert resp.status_code == 400
    resp = client.post(f"/api/diagnostic/{draft_pack_id}", json={"answers": {}})
    assert resp.status_code == 400


def test_session_rejects_placeholder_pack(client: TestClient, draft_pack_id: str) -> None:
    _register_student(client)
    resp = client.post("/api/session", json={"pack_id": draft_pack_id})
    assert resp.status_code == 400
    assert "isn't ready" in resp.json()["detail"]


def test_placeholder_gate_blocks_authored_pack_until_formal_ready_status(
    client: TestClient,
    draft_pack_id: str,
) -> None:
    """A fully authored pack still marked draft is blocked from student sessions.

    Under the Phase 2a gate the formal status field is what blocks student
    sessions, not the old free-text source tag. A draft pack returns 400.
    """
    _register_student(client)
    resp = client.post("/api/session", json={"pack_id": draft_pack_id})
    assert resp.status_code == 400
    assert "isn't ready" in resp.json()["detail"]


def test_pack_concept_detail_returns_micro_lesson(client: TestClient, ready_pack_id: str) -> None:
    body = client.get(f"/api/pack/{ready_pack_id}/concept/wave_energy_transfer").json()
    assert body["concept_id"] == "wave_energy_transfer"
    assert "explanation" in body
    assert "worked_example" in body
    assert "your_turn_question" in body
    assert "hint_ladder" in body
    assert body["source_ref"].startswith(("NCEA", "NZQA"))
    body = client.get("/api/pack/ncea_l1_physics_waves/concept/wave_energy_transfer").json()
    assert body["concept_id"] == "wave_energy_transfer"
    assert "explanation" in body
    assert "worked_example" in body
    assert "your_turn_question" in body
    assert "hint_ladder" in body
    assert body["source_ref"].startswith(("NCEA", "NZQA"))


def test_chat_memory_returns_learner_state(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    mem = client.get(f"/api/chat/memory/{ready_pack_id}").json()
    assert mem["pack_id"] == ready_pack_id
    assert "concept_states" in mem
    assert "weak_concepts" in mem
    assert "untouched_concepts" in mem
    assert "next_focus" in mem
    assert "time_spent_minutes" in mem
    _register_student(client)
    mem = client.get("/api/chat/memory/ncea_l1_physics_waves").json()
    assert mem["pack_id"] == "ncea_l1_physics_waves"
    assert "concept_states" in mem
    assert "weak_concepts" in mem
    assert "untouched_concepts" in mem
    assert "next_focus" in mem
    assert "time_spent_minutes" in mem


def test_chat_practice_returns_hint_ladder(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    body = client.get(f"/api/chat/practice/{ready_pack_id}/wave_energy_transfer").json()
    assert body["found"] is True
    assert body["concept_id"] == "wave_energy_transfer"
    assert body["hint_ladder"]
    assert "source_ref" in body
    _register_student(client)
    body = client.get("/api/chat/practice/ncea_l1_physics_waves/wave_energy_transfer").json()
    assert body["found"] is True
    assert body["concept_id"] == "wave_energy_transfer"
    assert body["hint_ladder"]
    assert "source_ref" in body


def test_chat_turn_requires_student_and_session(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    sid = start["session_id"]
    resp = client.post(f"/api/chat/{sid}", json={"message": "Explain this"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["role"] == "assistant"
    assert body["content"]
    assert body["concept_id"] == start["concept_id"]
    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": "ncea_l1_physics_waves"}).json()
    sid = start["session_id"]
    resp = client.post(f"/api/chat/{sid}", json={"message": "Explain this"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["role"] == "assistant"
    assert body["content"]
    assert body["concept_id"] == start["concept_id"]


def test_chat_start_honours_selected_concept(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    start = client.post(
        "/api/chat/start",
        json={"pack_id": ready_pack_id, "concept_id": "sound_energy"},
    ).json()
    assert start["concept_id"] == "sound_energy"
    _register_student(client)
    start = client.post(
        "/api/chat/start",
        json={"pack_id": "ncea_l1_physics_waves", "concept_id": "sound_energy"},
    ).json()
    assert start["concept_id"] == "sound_energy"


def test_chat_start_falls_back_when_concept_invalid(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    start = client.post(
        "/api/chat/start",
        json={"pack_id": ready_pack_id, "concept_id": "not_a_real_concept"},
    ).json()
    assert start["concept_id"] == "wave_energy_transfer"
    _register_student(client)
    start = client.post(
        "/api/chat/start",
        json={"pack_id": "ncea_l1_physics_waves", "concept_id": "not_a_real_concept"},
    ).json()
    assert start["concept_id"] == "wave_energy_transfer"


def test_chat_start_rejects_placeholder_pack(client: TestClient, draft_pack_id: str) -> None:
    _register_student(client)
    resp = client.post(
        "/api/chat/start",
        json={"pack_id": draft_pack_id},
    )
    assert resp.status_code == 400
    assert "isn't ready" in resp.json()["detail"]


def test_chat_turn_ignores_invalid_concept_id(client: TestClient, ready_pack_id: str) -> None:
    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    sid = start["session_id"]
    resp = client.post(
        f"/api/chat/{sid}",
        json={"message": "Explain this", "concept_id": "not_a_real_concept"},
    )
    assert resp.status_code == 200
    assert resp.json()["concept_id"] == start["concept_id"]
    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": "ncea_l1_physics_waves"}).json()
    sid = start["session_id"]
    resp = client.post(
        f"/api/chat/{sid}",
        json={"message": "Explain this", "concept_id": "not_a_real_concept"},
    )
    assert resp.status_code == 200
    assert resp.json()["concept_id"] == start["concept_id"]


def test_chat_start_returns_concept_sequence(client: TestClient, ready_pack_id: str) -> None:
    """chat_start exposes the full ordered concept list and the current index."""
    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    assert "concepts" in start
    assert "concept_index" in start
    assert start["concepts"] == [
        "wave_energy_transfer", "sound_energy", "light_energy",
        "wave_energy_dissipation", "wave_power",
    ]
    assert start["concept_index"] == 0
    assert start["concept_id"] == "wave_energy_transfer"
    _register_student(client)
    start = client.post(
        "/api/chat/start",
        json={"pack_id": "ncea_l1_physics_waves", "concept_id": "sound_energy"},
    ).json()
    assert start["concepts"] == [
        "wave_energy_transfer", "sound_energy", "light_energy",
        "wave_energy_dissipation", "wave_power",
    ]
    assert start["concept_index"] == 1
    assert start["concept_id"] == "sound_energy"


def test_chat_start_concept_index_for_last_concept(client: TestClient, ready_pack_id: str) -> None:
    """concept_index reflects the position when starting from the last concept."""
    _register_student(client)
    start = client.post(
        "/api/chat/start",
        json={"pack_id": ready_pack_id, "concept_id": "wave_power"},
    ).json()
    assert start["concept_index"] == 4
    assert start["concept_id"] == "wave_power"
    assert start["concepts"][-1] == "wave_power"


def test_parse_advance_marker_advances_to_next() -> None:
    """Unit test: marker is stripped and concept advances."""
    from edututor_api.main import _parse_advance_marker

    concepts = ["wave_speed", "refraction", "reflection"]
    reply = "You've got Wave Speed. Let's move on to Refraction.\n<<NEXT_CONCEPT>>"
    cleaned, new_id = _parse_advance_marker(reply, concepts, "wave_speed")
    assert "<<NEXT_CONCEPT>>" not in cleaned
    assert new_id == "refraction"


def test_parse_advance_marker_no_marker_keeps_concept() -> None:
    """Unit test: without the marker the concept stays the same."""
    from edututor_api.main import _parse_advance_marker

    concepts = ["wave_speed", "refraction", "reflection"]
    reply = "Great work on wave speed. Keep practicing."
    cleaned, new_id = _parse_advance_marker(reply, concepts, "wave_speed")
    assert cleaned == reply
    assert new_id == "wave_speed"


def test_parse_advance_marker_at_last_concept_stays() -> None:
    """Unit test: marker at the last concept does not advance past the end."""
    from edututor_api.main import _parse_advance_marker

    concepts = ["wave_speed", "refraction", "reflection"]
    reply = "You've mastered everything! Well done.\n<<NEXT_CONCEPT>>"
    cleaned, new_id = _parse_advance_marker(reply, concepts, "reflection")
    assert "<<NEXT_CONCEPT>>" not in cleaned
    assert new_id == "reflection"


def test_parse_advance_marker_multiple_occurrences() -> None:
    """Unit test: multiple markers are all stripped."""
    from edututor_api.main import _parse_advance_marker

    concepts = ["wave_speed", "refraction", "reflection"]
    reply = "Done!\n<<NEXT_CONCEPT>>\n<<NEXT_CONCEPT>>"
    cleaned, new_id = _parse_advance_marker(reply, concepts, "wave_speed")
    assert "<<NEXT_CONCEPT>>" not in cleaned
    assert new_id == "refraction"


def test_pack_ready_endpoint_rejects_placeholder_pack(
    client: TestClient, draft_pack_id: str
) -> None:
    _register_student(client)
    resp = client.get(f"/api/packs/{draft_pack_id}/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ready"] is False
    assert "content QA gate" in body["reason"]


@pytest.fixture
def ready_pack_id(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[str]:
    """Return a pack id whose status is temporarily forced to ready for tests
    that exercise live student endpoints. The fixture restores status afterwards.
    """
    import edututor_api.main as main
    pack_id = "ncea_l1_physics_waves"
    pack = main._registry.require(pack_id)
    original_status = pack.status
    pack.status = "ready"
    try:
        yield pack_id
    finally:
        pack.status = original_status


@pytest.fixture
def draft_pack_id(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[str]:
    """Return a pack id whose status is temporarily forced to draft for tests
    that exercise the placeholder/not-ready gate. The fixture restores status
    afterwards. Uses ib_myp_mathematics_linear, which is live-ready in the
    authored content set, so the gate is exercised purely via the status field.
    """
    import edututor_api.main as main
    pack_id = "ib_myp_mathematics_linear"
    pack = main._registry.require(pack_id)
    original_status = pack.status
    pack.status = "draft"
    try:
        yield pack_id
    finally:
        pack.status = original_status


def test_pack_ready_endpoint_flags_unverified_real_pack(client: TestClient) -> None:
    """A verified pack now returns ready=True under the Phase 2a gate."""
    _register_student(client)
    resp = client.get("/api/packs/ncea_l1_physics_waves/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ready"] is True
    assert body["reason"] is None


def test_unknown_chat_session_returns_friendly_fallback_not_raw_error(client: TestClient) -> None:
    """A non-2xx status is required so the frontend's session_expired recovery
    (auto re-opening a fresh session) actually triggers instead of being treated
    as a normal 200 reply."""
    _register_student(client)
    resp = client.post("/api/chat/no-such-session", json={"message": "hello"})
    assert resp.status_code == 404
    body = resp.json()
    assert body["session_expired"] is True
    assert "having trouble" in body["content"]
    assert "unknown session" not in body["content"]


def test_active_course_persists_server_side_across_new_clients(
    client: TestClient, tmp_path: Path
) -> None:
    """The active course/concept must be readable from a brand-new client bound
    to the same account (simulating a second browser/device), not just the
    client that set it — this is what makes cross-device resume work."""
    import edututor_api.main as main

    _register_student(client)
    assert client.get("/auth/active-course").json() == {"pack_id": None, "concept_id": None}

    put = client.put(
        "/auth/active-course",
        json={"pack_id": "ncea_l1_physics_waves", "concept_id": "wave_speed"},
    )
    assert put.status_code == 200
    assert put.json() == {"pack_id": "ncea_l1_physics_waves", "concept_id": "wave_speed"}

    session_cookie = client.cookies.get("iknow_session")
    assert session_cookie

    # A second client with the same session cookie stands in for a different
    # browser/device signed into the same account.
    with TestClient(main.app) as other_client:
        other_client.cookies.set("iknow_session", session_cookie)
        resp = other_client.get("/auth/active-course")
        assert resp.status_code == 200
        assert resp.json() == {"pack_id": "ncea_l1_physics_waves", "concept_id": "wave_speed"}


def test_active_course_clears(client: TestClient) -> None:
    _register_student(client)
    client.put("/auth/active-course", json={"pack_id": "ncea_l1_physics_waves", "concept_id": None})
    cleared = client.put("/auth/active-course", json={"pack_id": None, "concept_id": None})
    assert cleared.json() == {"pack_id": None, "concept_id": None}
    assert client.get("/auth/active-course").json() == {"pack_id": None, "concept_id": None}


def test_chat_logs_llm_failure(
    client: TestClient,
    ready_pack_id: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging
    caplog.set_level(logging.ERROR, logger="iknow.api")
    _register_student(client)
    start = client.post("/api/chat/start", json={"pack_id": ready_pack_id}).json()
    sid = start["session_id"]

    import edututor_api.main as main

    async def boom(*args: Any, **kwargs: Any) -> str:
        raise RuntimeError("provider refused")

    # Monkeypatch the provider-level client instance's bound complete method.
    # The fixture runs offline with a StubLLMClient; replace its complete method.
    main._llm.complete = boom  # type: ignore[method-assign]
    resp = client.post(f"/api/chat/{sid}", json={"message": "Explain this"})
    assert resp.status_code == 200
    body = resp.json()
    # On LLM failure the endpoint returns a deterministic rule-based fallback
    # (not the raw provider error), and the failure is still logged.
    assert body["content"].strip()
    assert "provider refused" not in body["content"]
    assert "Wave Energy Transfer" in body["content"]  # fallback names the active concept
    assert any("iknow.error" in rec.message for rec in caplog.records)


def test_parent_linking_and_dashboard(client: TestClient) -> None:
    student = _register_student(client, email="student2@example.com")
    _ = _register_parent(client, email="parent2@example.com")

    # Link child by email (with student consent).
    approved = _link_child_with_consent(
        client, "student2@example.com", "parent2@example.com"
    )
    assert approved["student_id"] == student["id"]

    # List children.
    children = client.get("/api/parent/children").json()["children"]
    assert any(c["linked_user_id"] == student["id"] for c in children)

    # Parent rollup includes time spent and next focus.
    rollup = client.get(f"/api/parent/{student['id']}").json()
    assert rollup["student_id"] == student["id"]
    assert "time_spent_minutes" in rollup
    assert "next_focus" in rollup

    # Unlink child.
    child = next(c for c in children if c["linked_user_id"] == student["id"])
    unlink = client.delete(
        f"/api/parent/children/{child['id']}"
    ).json()
    assert unlink["status"] == "unlinked"
    children = client.get("/api/parent/children").json()["children"]
    assert not any(c["linked_user_id"] == student["id"] for c in children)


def test_tutor_system_prompt_contains_dsl_and_guardrails(
    client: TestClient,
    ready_pack_id: str,
) -> None:
    """The chat tutor prompt must instruct the model to use the iKnow rich-content
    DSL, stay within pack content, cite source_ref, and provide interactive scaffolding."""
    import edututor_api.main as main

    _register_student(client)
    pack = main._registry.require(ready_pack_id)
    content = pack.content_for(pack.concepts[0])
    prompt = main._build_tutor_system_prompt(
        pack,
        pack.concepts[0],
        None,
        content,
    )
    lower = prompt.lower()
    # Rich-content DSL instructions
    assert "```iknow-chart" in prompt
    assert "```iknow-diagram" in prompt
    assert "```iknow-table" in prompt
    assert "```iknow-pie" in prompt
    assert "never use raw html/svg" in lower
    # Diagram kind names must match the renderer aliases
    assert "kind=freebody" in lower or "kind=fbd" in lower or "kind=forces" in lower
    assert "kind=slope" in lower or "kind=incline" in lower or "kind=plane" in lower
    assert "kind=projectile" in lower or "kind=rocket" in lower
    assert "kind=meeting" in lower or "kind=separating" in lower
    assert "kind=axes" in lower or "kind=graph" in lower
    # Scope + source + guardrails
    assert "stay within the authored concept" in lower
    assert "do not invent curriculum facts" in lower
    assert "source_ref" in lower
    # Interactive scaffolding
    assert "interactive scaffolding" in lower
    assert "ask the student to point/label parts" in lower
    assert "identify a force vector" in lower
    assert "fill a table" in lower
    # Anti-filler + hint-ladder
    assert "never say \"as an ai\"" in lower
    assert "hint-ladder enforcement" in lower


def test_parent_cannot_access_unlinked_student(client: TestClient) -> None:
    student = _register_student(client, email="unlinked-student@example.com")
    _register_parent(client, email="unlinked-parent@example.com")
    resp = client.get(f"/api/parent/{student['id']}")
    assert resp.status_code == 403


def test_student_can_become_parent_and_keep_profile(client: TestClient) -> None:
    student = _register_student(client, email="student-become-parent@example.com")
    original_id = student["id"]
    res = client.post("/auth/become-parent").json()
    assert res["user"]["id"] == original_id
    assert res["user"]["role"] == "parent"

    # A converted parent has no child profiles yet but can access parent-only routes.
    me = client.get("/auth/me").json()
    assert me["role"] == "parent"


def test_parent_can_manage_child_courses(client: TestClient, ready_pack_id: str) -> None:
    student = _register_student(client, email="student-courses@example.com")
    _register_parent(client, email="parent-courses@example.com")
    _link_child_with_consent(
        client, "student-courses@example.com", "parent-courses@example.com"
    )

    # Initially the child has no selected courses.
    courses = client.get(f"/api/parent/{student['id']}/courses").json()["courses"]
    assert courses == []

    # Add a course.
    resp = client.post(
        f"/api/parent/{student['id']}/courses",
        json={"selected_pack_ids": [ready_pack_id]},
    )
    assert resp.status_code == 200
    courses = client.get(f"/api/parent/{student['id']}/courses").json()["courses"]
    assert any(c["pack_id"] == ready_pack_id for c in courses)

    # Remove the course.
    resp = client.post(
        f"/api/parent/{student['id']}/courses",
        json={"selected_pack_ids": []},
    )
    assert resp.status_code == 200
    courses = client.get(f"/api/parent/{student['id']}/courses").json()["courses"]
    assert courses == []


def test_parent_report_is_parent_safe_and_includes_time(
    client: TestClient, ready_pack_id: str
) -> None:
    student = _register_student(client, email="student-report@example.com")
    start = client.post("/api/session", json={"pack_id": ready_pack_id}).json()
    sid = start["session_id"]
    client.post(f"/api/session/{sid}/turn", json={"answer": start["sample_answers"]["strong"]})

    _register_parent(client, email="parent-report@example.com")
    _link_child_with_consent(
        client, "student-report@example.com", "parent-report@example.com"
    )

    report = client.get(f"/api/parent/{student['id']}/report").json()
    assert len(report) == 1
    session = report[0]
    assert "started_at" in session
    assert "total_time_seconds" in session
    assert "attempts" in session
    for attempt in session["attempts"]:
        assert "concept_id" in attempt
        assert "band" in attempt
        assert "display_state" in attempt
        assert "hurdle" in attempt
        assert "time_spent_seconds" in attempt
        # Parent-safe invariants: no raw answer or question text.
        assert "answer" not in attempt
        assert "question" not in attempt
