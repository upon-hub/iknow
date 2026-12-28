"""Guard against signing login tokens with the public default secret."""

from __future__ import annotations

import pytest

from edututor_api.config import DEFAULT_SESSION_SECRET, check_session_secret


def test_production_refuses_default_secret() -> None:
    with pytest.raises(RuntimeError, match="public default"):
        check_session_secret("production", DEFAULT_SESSION_SECRET)


def test_production_refuses_short_secret() -> None:
    with pytest.raises(RuntimeError, match="shorter than"):
        check_session_secret("production", "too-short")


def test_production_accepts_long_random_secret() -> None:
    assert check_session_secret("production", "a" * 16 + "b" * 16) == []


def test_development_warns_but_starts_with_default() -> None:
    problems = check_session_secret("development", DEFAULT_SESSION_SECRET)
    assert problems == ["SESSION_SECRET is the public default from the repo"]
