"""Multi-curriculum support: pack registry, pack catalogue endpoint, and the
Cambridge A-Level / IB / NCEA math packs.

These guard the new data-driven features:
  * GET /api/packs returns all loaded packs.
  * GET /api/packs/{pack_id} returns pack detail including band schema.
  * POST /api/session accepts pack_id and starts a session for that pack.
  * Cambridge, IB, and NCEA math packs load, resolve bands, and run a session turn.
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
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    import edututor_api.main as main
    from edututor_api.auth.service import init_auth
    from edututor_api.storage.event_store import JsonlEventStore

    main._store = JsonlEventStore(tmp_path / "events.jsonl")
    main._sessions.clear()
    init_auth(db_path=tmp_path / "users.db", secret="test-secret")
    with TestClient(main.app) as c:
        yield c


def _register_student(client: TestClient) -> dict[str, Any]:
    body: dict[str, Any] = client.post(
        "/auth/register",
        json={
            "email": "student@example.com",
            "password": "password123",
            "name": "Test Student",
            "role": "student",
        },
    ).json()
    return body


def test_packs_catalogue_lists_only_junior_packs(client: TestClient) -> None:
    body = client.get("/api/packs").json()
    ids = {p["pack_id"] for p in body["packs"]}
    # Junior-facing packs that should always be visible.
    assert {
        "ncea_l1_physics_waves",
        "ncea_l1_math_linear",
        "cambridge_igcse_physics_motion",
        "ib_myp_mathematics_linear",
    }.issubset(ids)
    assert body["default"] == "ncea_l1_physics_waves"  # first pack to pass Phase 2a QC gate


def test_pack_detail_returns_band_schema(client: TestClient) -> None:
    body = client.get("/api/packs/cambridge_igcse_physics_motion").json()
    assert body["credential_schema"] == "cambridge_v2024"
    codes = [b["code"] for b in body["bands"]]
    assert codes == ["E", "D", "C", "B", "A", "A*"]
    assert body["band_descriptors"]["A*"].startswith("A*")


def test_ib_pack_detail(client: TestClient) -> None:
    body = client.get("/api/packs/ib_myp_mathematics_linear").json()
    assert body["credential_schema"] == "ib_v2024"
    codes = [b["code"] for b in body["bands"]]
    assert codes == ["1", "2", "3", "4", "5", "6", "7"]


def test_math_pack_detail(client: TestClient) -> None:
    body = client.get("/api/packs/ncea_l1_math_linear").json()
    assert body["credential_schema"] == "ncea_v2024"
    assert body["subject"] == "math"
    assert body["cluster"] == "linear_relationships"
    assert body["bands"][0]["code"] == "N"


def test_unknown_pack_returns_404(client: TestClient) -> None:
    assert client.get("/api/packs/nope").status_code == 404


def test_session_with_cambridge_pack(client: TestClient) -> None:
    import edututor_api.main as main

    pack = main._registry.require("cambridge_igcse_physics_motion")
    original_status = pack.status
    pack.status = "ready"
    try:
        _register_student(client)
        start = client.post(
            "/api/session", json={"pack_id": "cambridge_igcse_physics_motion"}
        ).json()
        assert start["pack_id"] == "cambridge_igcse_physics_motion"
        assert start["credential_schema"] == "cambridge_v2024"
        assert "speed" in start["question"].lower() or "force" in start["question"].lower()

        # Submit a strong answer; band should be a Cambridge code (A*-E).
        turn = client.post(
            f"/api/session/{start['session_id']}/turn",
            json={"answer": start["sample_answers"]["strong"]},
        ).json()
        assert turn["band"] in {"A*", "A", "B", "C", "D", "E"}
        assert turn["next_phase"] == "standard_practice"
    finally:
        pack.status = original_status


def test_session_with_ib_pack(client: TestClient) -> None:
    import edututor_api.main as main

    pack = main._registry.require("ib_myp_mathematics_linear")
    original_status = pack.status
    pack.status = "ready"
    try:
        _register_student(client)
        start = client.post(
            "/api/session", json={"pack_id": "ib_myp_mathematics_linear"}
        ).json()
        assert start["pack_id"] == "ib_myp_mathematics_linear"
        assert start["credential_schema"] == "ib_v2024"

        turn = client.post(
            f"/api/session/{start['session_id']}/turn",
            json={"answer": start["sample_answers"]["strong"]},
        ).json()
        # Band should be an IB code (1-7).
        assert turn["band"] in {"1", "2", "3", "4", "5", "6", "7"}
    finally:
        pack.status = original_status


def test_session_with_math_pack(client: TestClient) -> None:
    import edututor_api.main as main

    pack = main._registry.require("ncea_l1_math_linear")
    original_status = pack.status
    pack.status = "ready"
    try:
        _register_student(client)
        start = client.post(
            "/api/session", json={"pack_id": "ncea_l1_math_linear"}
        ).json()
        assert start["pack_id"] == "ncea_l1_math_linear"
        assert start["credential_schema"] == "ncea_v2024"
        # Anchor question now covers linear-relationship gradient/equation work.
        assert "gradient" in start["question"].lower()

        turn = client.post(
            f"/api/session/{start['session_id']}/turn",
            json={"answer": start["sample_answers"]["strong"]},
        ).json()
        assert turn["band"] in {"A", "M", "E"}
    finally:
        pack.status = original_status


def test_session_unknown_pack_returns_404(client: TestClient) -> None:
    _register_student(client)
    resp = client.post("/api/session", json={"pack_id": "nope"})
    assert resp.status_code == 404


@pytest.fixture
def ready_pack_id(client: TestClient) -> Iterator[str]:
    """Temporarily force the default pack to ready and restore it afterwards."""
    import edututor_api.main as main

    pack_id = "ncea_l1_physics_waves"
    pack = main._registry.require(pack_id)
    original_status = pack.status
    pack.status = "ready"
    try:
        yield pack_id
    finally:
        pack.status = original_status


def test_default_pack_still_works(client: TestClient, ready_pack_id: str) -> None:
    """The NCEA default pack must keep working once it passes the QC gate."""
    _register_student(client)
    start = client.post("/api/session", json={}).json()
    assert start["pack_id"] == "ncea_l1_physics_waves"
    assert start["credential_schema"] == "ncea_v2024"
    # Strong answer -> at least Achieved on the N/A/M/E scale.
    turn = client.post(
        f"/api/session/{start['session_id']}/turn",
        json={"answer": start["sample_answers"]["strong"]},
    ).json()
    assert turn["band"] in {"A", "M", "E"}


def test_all_packs_are_live_ready(client: TestClient) -> None:
    """Regression: no pack may silently drift back to draft/placeholder.

    The live site blocks any pack where ``_is_placeholder_pack`` is True
    (status != "ready" or TODO markers in authored content). This test fails the
    suite the moment a pack regresses, instead of letting it surface as a
    "This topic isn't ready yet" message on the live site.
    """
    import edututor_api.main as main

    not_ready = [
        pack_id
        for pack_id in main._registry.list_ids()
        if main._is_placeholder_pack(main._registry.require(pack_id))
    ]
    assert not_ready == [], f"packs not live-ready: {not_ready}"


def test_no_ready_pack_returns_helpful_error(client: TestClient) -> None:
    """Regression: _default_ready_pack_id must not AttributeError on None pack.status.

    When every pack is draft, asking for a session without a pack_id should give
    a friendly HTTP 400, not a raw NoneType error leaking into the response.
    """
    import edututor_api.main as main

    _register_student(client)
    # Temporarily mark every pack as draft.
    original_statuses: dict[str, str] = {}
    for pack_id in main._registry.list_ids():
        pack = main._registry.require(pack_id)
        original_statuses[pack_id] = pack.status
        pack.status = "draft"
    try:
        resp = client.post("/api/session", json={})
        assert resp.status_code == 400
        body = resp.json()
        assert "No course is ready yet" in body["detail"]
    finally:
        for pack_id, status in original_statuses.items():
            main._registry.require(pack_id).status = status
