"""Multi-curriculum support: pack registry, pack catalogue endpoint, and the
Cambridge A-Level / IB packs.

These guard the new data-driven features:
  * GET /api/packs returns all loaded packs.
  * GET /api/packs/{pack_id} returns pack detail including band schema.
  * POST /api/session accepts pack_id and starts a session for that pack.
  * Cambridge and IB packs load, resolve bands, and run a session turn.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    import edututor_api.main as main
    from edututor_api.auth.service import init_auth
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._sessions.clear()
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


def test_packs_catalogue_lists_all_three_packs(client: TestClient) -> None:
    body = client.get("/api/packs").json()
    ids = {p["pack_id"] for p in body["packs"]}
    assert ids == {
        "ncea_l1_physics_waves",
        "cambridge_a_level_physics_mechanics",
        "ib_physics_measurements",
    }
    assert body["default"] == "ncea_l1_physics_waves"


def test_pack_detail_returns_band_schema(client: TestClient) -> None:
    body = client.get("/api/packs/cambridge_a_level_physics_mechanics").json()
    assert body["credential_schema"] == "cambridge_v2024"
    codes = [b["code"] for b in body["bands"]]
    assert codes == ["E", "D", "C", "B", "A", "A*"]
    assert body["band_descriptors"]["A*"].startswith("Grade A*")


def test_ib_pack_detail(client: TestClient) -> None:
    body = client.get("/api/packs/ib_physics_measurements").json()
    assert body["credential_schema"] == "ib_v2024"
    codes = [b["code"] for b in body["bands"]]
    assert codes == ["1", "2", "3", "4", "5", "6", "7"]


def test_unknown_pack_returns_404(client: TestClient) -> None:
    assert client.get("/api/packs/nope").status_code == 404


def test_session_with_cambridge_pack(client: TestClient) -> None:
    _register_student(client)
    start = client.post(
        "/api/session", json={"pack_id": "cambridge_a_level_physics_mechanics"}
    ).json()
    assert start["pack_id"] == "cambridge_a_level_physics_mechanics"
    assert start["credential_schema"] == "cambridge_v2024"
    assert "accelerates" in start["question"].lower()

    # Submit a strong answer; band should be a Cambridge code (A*-E).
    turn = client.post(
        f"/api/session/{start['session_id']}/turn",
        json={"answer": "The object accelerates because a resultant force acts on it; by Newton\u0027s second law F=ma, so acceleration is proportional to force and inversely proportional to mass."},
    ).json()
    assert turn["band"] in {"A*", "A", "B", "C", "D", "E"}
    assert turn["next_phase"] == "standard_practice"


def test_session_with_ib_pack(client: TestClient) -> None:
    _register_student(client)
    start = client.post(
        "/api/session", json={"pack_id": "ib_physics_measurements"}
    ).json()
    assert start["pack_id"] == "ib_physics_measurements"
    assert start["credential_schema"] == "ib_v2024"

    turn = client.post(
        f"/api/session/{start['session_id']}/turn",
        json={"answer": "The object accelerates because a resultant force acts on it; by Newton\u0027s second law F=ma, so acceleration is proportional to force and inversely proportional to mass."},
    ).json()
    # Band should be an IB code (1-7).
    assert turn["band"] in {"1", "2", "3", "4", "5", "6", "7"}


def test_session_unknown_pack_returns_404(client: TestClient) -> None:
    _register_student(client)
    resp = client.post("/api/session", json={"pack_id": "nope"})
    assert resp.status_code == 404


def test_default_pack_still_works(client: TestClient) -> None:
    """The NCEA default pack must keep working unchanged."""
    _register_student(client)
    start = client.post("/api/session", json={}).json()
    assert start["pack_id"] == "ncea_l1_physics_waves"
    assert start["credential_schema"] == "ncea_v2024"
    # Strong answer -> at least Achieved on the N/A/M/E scale.
    turn = client.post(
        f"/api/session/{start['session_id']}/turn",
        json={"answer": "The object accelerates because a resultant force acts on it; by Newton\u0027s second law F=ma, so acceleration is proportional to force and inversely proportional to mass."},
    ).json()
    assert turn["band"] in {"A", "M", "E"}
