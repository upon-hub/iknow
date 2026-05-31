"""API integration test — drives a full session through the HTTP layer with the
offline heuristic grader, and checks the parent rollup stays score-free.

Uses a temp data dir so the test never touches real event data."""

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
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._sessions.clear()
    with TestClient(main.app) as c:
        yield c


def test_health_reports_offline_grading(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["grading"] == "offline-heuristic"


def test_full_session_flow_and_grading_is_answer_responsive(client: TestClient) -> None:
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
    start = client.post("/api/session", json={"student_id": "student_a"}).json()
    sid = start["session_id"]
    client.post(f"/api/session/{sid}/turn", json={"answer": start["sample_answers"]["strong"]})

    rollup = client.get("/api/parent/student_a").json()
    assert rollup["student_id"] == "student_a"
    assert rollup["total_sessions"] == 1
    assert len(rollup["concepts"]) == 1
    # The whole rollup payload must never leak a numeric mastery score.
    assert "score" not in str(rollup)


def test_turn_payload_keeps_raw_score_out_of_parent_view(client: TestClient) -> None:
    start = client.post("/api/session", json={"student_id": "student_a"}).json()
    sid = start["session_id"]
    turn = client.post(
        f"/api/session/{sid}/turn", json={"answer": start["sample_answers"]["strong"]}
    ).json()
    # Score exists for internal use but must not be in the parent sub-object.
    assert "score" in turn["mastery"]["internal"]
    assert "score" not in turn["mastery"]["parent"]
