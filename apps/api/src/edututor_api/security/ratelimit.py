"""In-process sliding-window rate limiter for credential endpoints.

Phase A runs one container, so an in-memory limiter is the honest fit: no Redis
to add, and the whole attack surface is behind one process. The interface is
deliberately the shape a Redis-backed limiter would have, so Phase B swaps the
storage without touching call sites.

Not a substitute for a reverse-proxy limit — this stops credential stuffing and
reset-token farming against a specific account, not volumetric abuse.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitDecision:
    """Outcome of one limiter check."""

    allowed: bool
    remaining: int
    retry_after_seconds: int


class SlidingWindowLimiter:
    """Counts hits per key inside a rolling window."""

    def __init__(self, *, limit: int, window_seconds: float) -> None:
        self._limit = limit
        self._window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, *, now: float | None = None) -> RateLimitDecision:
        """Record an attempt against ``key`` and say whether it is allowed."""

        moment = time.monotonic() if now is None else now
        with self._lock:
            bucket = self._hits[key]
            cutoff = moment - self._window
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._limit:
                retry_after = max(1, int(bucket[0] + self._window - moment) + 1)
                return RateLimitDecision(False, 0, retry_after)
            bucket.append(moment)
            return RateLimitDecision(True, self._limit - len(bucket), 0)

    def reset(self, key: str) -> None:
        """Forget a key — called after a successful login so one bad password
        followed by the right one doesn't count against the user."""

        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        """Drop all state (tests)."""

        with self._lock:
            self._hits.clear()


# Shared limiters. Tuned for a household-scale pilot: strict enough to stop
# online guessing, loose enough that a forgetful teenager isn't locked out.
login_limiter = SlidingWindowLimiter(limit=8, window_seconds=300)
password_reset_limiter = SlidingWindowLimiter(limit=5, window_seconds=900)
mfa_limiter = SlidingWindowLimiter(limit=6, window_seconds=300)
admin_write_limiter = SlidingWindowLimiter(limit=120, window_seconds=60)


def reset_all_limiters() -> None:
    """Clear every shared limiter (used by the test fixtures)."""

    for limiter in (login_limiter, password_reset_limiter, mfa_limiter, admin_write_limiter):
        limiter.clear()
