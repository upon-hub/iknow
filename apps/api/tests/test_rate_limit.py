"""Tests for the in-memory auth rate limiter.

Covers:
  (a) requests under the limit pass through to the handler,
  (b) exceeding the limit returns 429,
  (c) different client IPs are isolated from each other,
  (d) the limiter resets once the sliding window elapses.

The HTTP-level tests use FastAPI's ``TestClient`` against a minimal app whose
routes carry the ``rate_limit`` dependency. Because Starlette's TestClient
always reports ``request.client.host == "testclient"`` (ignoring
``X-Forwarded-For``), a tiny test-only middleware rewrites ``scope["client"]``
from the request's ``X-Forwarded-For`` header so per-IP isolation is
exercisable. A final end-to-end test boots the real auth router to prove the
wiring in ``routes.py`` actually triggers 429 on ``/auth/login``.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from edututor_api.auth.rate_limit import rate_limit, reset_rate_limiter


def _install_xff_middleware(app: FastAPI) -> None:
    """Test-only middleware: honour ``X-Forwarded-For`` as the client IP.

    Starlette's TestClient hardcodes ``scope["client"] = ("testclient", …)``
    and ignores forwarded headers, so without this the limiter cannot
    distinguish IPs in tests. This mirrors what a real reverse proxy would
    do in production and only runs in the test app — never in the real app.
    """

    @app.middleware("http")
    async def xff(request: Request, call_next: Any) -> JSONResponse | Any:
        xff_header = request.headers.get("x-forwarded-for")
        if xff_header:
            request.scope["client"] = (xff_header.split(",")[0].strip(), 0)
        return await call_next(request)


@pytest.fixture(autouse=True)
def _clear_limiter_state() -> Iterator[None]:
    """Ensure each test starts with an empty limiter store."""
    reset_rate_limiter()
    yield
    reset_rate_limiter()


@pytest.fixture
def app() -> FastAPI:
    """A minimal FastAPI app with rate-limited echo routes (no DB required)."""
    app = FastAPI()
    _install_xff_middleware(app)

    @app.post("/limited", dependencies=[Depends(rate_limit(3, 1))])
    async def limited_route(request: Request) -> dict[str, str]:
        return {"ok": "yes"}

    @app.post("/other")
    async def other(request: Request) -> dict[str, str]:
        return {"ok": "yes"}

    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def test_allowed_requests_pass(client: TestClient) -> None:
    """Requests within the limit reach the handler (a)."""
    for _ in range(3):
        resp = client.post("/limited", headers={"x-forwarded-for": "10.0.0.1"})
        assert resp.status_code == 200
        assert resp.json() == {"ok": "yes"}


def test_exceeding_limit_returns_429(client: TestClient) -> None:
    """The 4th hit on a 3-per-1s limit is rejected with 429 (b)."""
    ip = "10.0.0.2"
    for _ in range(3):
        client.post("/limited", headers={"x-forwarded-for": ip})
    resp = client.post("/limited", headers={"x-forwarded-for": ip})
    assert resp.status_code == 429
    assert "Too many requests" in resp.json()["detail"]


def test_different_ips_are_isolated(client: TestClient) -> None:
    """Exhausting the limit from one IP must not block a different IP (c)."""
    a = "10.0.0.3"
    b = "10.0.0.4"
    for _ in range(3):
        client.post("/limited", headers={"x-forwarded-for": a})
    # 'a' is now blocked...
    assert client.post("/limited", headers={"x-forwarded-for": a}).status_code == 429
    # ...but 'b' is unaffected.
    assert client.post("/limited", headers={"x-forwarded-for": b}).status_code == 200


def test_limiter_resets_after_window(client: TestClient) -> None:
    """After the window elapses, hits are allowed again (d)."""
    ip = "10.0.0.5"
    for _ in range(3):
        client.post("/limited", headers={"x-forwarded-for": ip})
    assert client.post("/limited", headers={"x-forwarded-for": ip}).status_code == 429
    # Window is 1s; sleep just past it so the sliding window drops all hits.
    time.sleep(1.1)
    assert client.post("/limited", headers={"x-forwarded-for": ip}).status_code == 200


def test_separate_endpoints_have_independent_buckets(client: TestClient) -> None:
    """A second route on the same IP does not share the first route's bucket."""
    ip = "10.0.0.6"
    for _ in range(3):
        client.post("/limited", headers={"x-forwarded-for": ip})
    assert client.post("/limited", headers={"x-forwarded-for": ip}).status_code == 429
    # A different path on the same IP is a separate key and stays open.
    assert client.post("/other", headers={"x-forwarded-for": ip}).status_code == 200


def test_cf_connecting_ip_is_preferred(client: TestClient) -> None:
    """Behind Cloudflare, ``CF-Connecting-IP`` wins over ``X-Forwarded-For``.

    In production the app sits behind Caddy + Cloudflare Tunnel, so the socket
    peer is always the proxy. The limiter must key on the real client IP from
    the forwarded headers, not ``127.0.0.1`` — otherwise every user collapses
    into one bucket and the whole site gets locked out.
    """
    # Two different real clients, same proxy peer (TestClient's fixed IP).
    for _ in range(3):
        client.post(
            "/limited",
            headers={"cf-connecting-ip": "203.0.113.7", "x-forwarded-for": "127.0.0.1"},
        )
    # Client A is now blocked...
    assert (
        client.post(
            "/limited",
            headers={"cf-connecting-ip": "203.0.113.7", "x-forwarded-for": "127.0.0.1"},
        ).status_code
        == 429
    )
    # ...but client B (different CF-Connecting-IP) is unaffected.
    assert (
        client.post(
            "/limited",
            headers={"cf-connecting-ip": "203.0.113.8", "x-forwarded-for": "127.0.0.1"},
        ).status_code
        == 200
    )


# ---------------------------------------------------------------------------
# End-to-end check against the real auth router (login route).
# Uses the same TestClient fixture pattern as the existing integration tests
# so the DB-backed auth surface is initialised in a temp dir.
# ---------------------------------------------------------------------------


@pytest.fixture
def auth_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    """Boot the real app with a temp auth DB so /auth/login is live."""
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
    reset_rate_limiter()
    with TestClient(main.app) as c:
        yield c
    reset_rate_limiter()


def _register(auth_client: TestClient, email: str) -> None:
    auth_client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "password123",
            "name": "Test",
            "role": "student",
        },
    )


def test_real_login_route_is_rate_limited(auth_client: TestClient) -> None:
    """The wired-in login limiter blocks after the configured limit is hit.

    The login route uses 10/300s. We send 10 (all failing logins, but that
    doesn't matter — the limiter runs as a dependency before the handler)
    and expect the 11th to return 429. The real app has no XFF middleware,
    so all requests share the TestClient's fixed ``testclient`` IP, which is
    exactly what we want here: a single bucket that fills up.
    """
    # Register from the same TestClient IP (register has its own bucket, so
    # it does not count against login).
    _register(auth_client, "rl@example.com")

    for _ in range(10):
        r = auth_client.post(
            "/auth/login",
            json={"email": "rl@example.com", "password": "wrong"},
        )
        # All 10 are 401 (bad password) — the limiter lets them through.
        assert r.status_code == 401
    # 11th is rate-limited.
    r = auth_client.post(
        "/auth/login",
        json={"email": "rl@example.com", "password": "wrong"},
    )
    assert r.status_code == 429