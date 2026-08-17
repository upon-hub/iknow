"""In-memory rate limiting for auth endpoints (brute-force protection).

Phase A is zero-infrastructure (no Redis), so this is a process-local
sliding-window limiter keyed by client IP + endpoint name. It is async-safe
via an ``asyncio.Lock`` and uses ``time.monotonic`` so wall-clock changes
never affect the window. Stale entries are purged opportunistically on every
check so the module-level dict cannot grow unbounded.

Usage as a FastAPI dependency::

    from edututor_api.auth.rate_limit import rate_limit

    @router.post("/login", dependencies=[Depends(rate_limit(10, 300))])
    async def login(request: Request) -> ...: ...

The dependency reads ``request.client.host`` and the route path to build the
limiter key, then raises ``HTTPException(429)`` when the limit is exceeded.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any

from fastapi import HTTPException, Request, status

__all__ = ["check_rate_limit", "rate_limit", "reset_rate_limiter"]

# ---------------------------------------------------------------------------
# Internal state
# ---------------------------------------------------------------------------

# Sliding-window store: key -> list of monotonic timestamps of allowed hits.
_hits: dict[str, list[float]] = {}

# Single module-level lock serialises all read/modify/write ops on _hits.
# A single lock is fine for Phase A — contention is per-process and low; the
# critical section is O(n) where n is the (small) per-key hit count.
_lock: asyncio.Lock = asyncio.Lock()

# Run cleanup once per this many checks to amortise the cost. Picking a prime
# keeps the cadence from synchronising with any fixed-rate caller.
_CLEANUP_EVERY = 37
_check_count = 0

# Tracks the auth DB path so the limiter resets when the auth store is
# reinitialised (happens per-test via ``init_auth``). In production this is
# set once and never changes, so the limiter state is stable across the
# process lifetime; in tests each fresh ``init_auth`` call gets a clean
# limiter, preventing cross-test rate-limit bleed.
_last_db_path: str | None = None


def _maybe_reset_on_reinit() -> None:
    """Clear limiter state if the auth DB was reinitialised since last check.

    The auth service (``edututor_api.auth.service``) exposes the current DB
    path as the module-level ``_db_path``. When ``init_auth`` is called (as
    the integration tests do per-test with a fresh temp path), this value
    changes; we detect that and wipe the in-memory buckets so one test's
    failed logins don't rate-limit the next test's legitimate logins.
    """
    global _last_db_path
    try:
        from edututor_api.auth.service import _db_path as current_db_path
    except ImportError:
        return
    current = str(current_db_path)
    if _last_db_path is not None and _last_db_path != current:
        _hits.clear()
    _last_db_path = current


def _now() -> float:
    """Monotonic clock — wall-clock changes never shift the window."""
    return time.monotonic()


async def _maybe_cleanup() -> None:
    """Drop keys whose every timestamp has aged out of any plausible window.

    Called opportunistically (every ``_CLEANUP_EVERY`` checks) under the lock.
    We don't know the max window across all callers, so we use a conservative
    horizon of one hour — any key with no hit in the last hour is dead weight.
    """
    global _check_count
    _check_count += 1
    if _check_count % _CLEANUP_EVERY != 0:
        return
    horizon = 3600.0  # 1 hour — conservative; covers the longest configured window
    cutoff = _now() - horizon
    stale = [k for k, ts in _hits.items() if not any(t > cutoff for t in ts)]
    for k in stale:
        del _hits[k]


async def check_rate_limit(key: str, limit: int, window_seconds: int) -> bool:
    """Return True if the request is allowed, False if the limit is exceeded.

    Implements a sliding window: only hits within the last ``window_seconds``
    count toward ``limit``. Allowed hits are recorded; denied hits are not
    (so a client hammering past the limit does not further extend its window).
    """
    async with _lock:
        _maybe_reset_on_reinit()
        await _maybe_cleanup()
        now = _now()
        cutoff = now - window_seconds
        bucket = [t for t in _hits.get(key, []) if t > cutoff]
        if len(bucket) >= limit:
            _hits[key] = bucket
            return False
        bucket.append(now)
        _hits[key] = bucket
        return True


def reset_rate_limiter() -> None:
    """Clear all rate-limit state. Intended for tests; not part of the public
    surface used at runtime."""
    _hits.clear()


# ---------------------------------------------------------------------------
# FastAPI dependency factory
# ---------------------------------------------------------------------------


def rate_limit(
    limit: int,
    window_seconds: int,
) -> Callable[..., Any]:
    """Build a FastAPI dependency that enforces ``limit`` hits per
    ``window_seconds`` per client IP + route path.

    Use it with ``Depends(rate_limit(10, 300))`` on any route that also takes a
    ``request: Request`` parameter. On exceed the dependency raises
    ``HTTPException(429)`` with a human-readable detail message.
    """

    async def _dep(request: Request) -> None:
        ip = _client_ip(request)
        key = f"{ip}:{request.url.path}"
        allowed = await check_rate_limit(key, limit, window_seconds)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    "Too many requests from this IP. "
                    f"Limit is {limit} per {window_seconds}s."
                ),
            )

    return _dep


def _client_ip(request: Request) -> str:
    """Resolve the real client IP behind the reverse-proxy chain.

    In production the app sits behind Caddy + Cloudflare Tunnel, so
    ``request.client.host`` is always the proxy (``127.0.0.1``) — keying the
    limiter on it would collapse every user into one bucket and lock out the
    whole site. Prefer the forwarded headers the proxies set, falling back to
    the socket peer only when none are present (e.g. local dev / tests).

    ``CF-Connecting-IP`` is set by Cloudflare; ``X-Forwarded-For`` by Caddy.
    We take the left-most entry of ``X-Forwarded-For`` (the original client),
    not the right-most (which can be spoofed by the client itself).
    """
    cf_ip = request.headers.get("cf-connecting-ip")
    if cf_ip:
        return cf_ip.strip()
    xff = request.headers.get("x-forwarded-for")
    if xff:
        first = xff.split(",")[0].strip()
        if first:
            return first
    client = request.client
    return client.host if client is not None else "unknown"