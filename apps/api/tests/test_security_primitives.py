"""Unit tests for the cross-cutting security primitives.

TOTP is checked against the RFC 6238 published vectors rather than against
itself, so a refactor cannot quietly break interoperability with real
authenticator apps.
"""

from __future__ import annotations

import base64

import pytest

from edututor_api.security import mfa
from edututor_api.security.crypto import (
    SecretDecryptionError,
    decrypt_secret,
    encrypt_secret,
    is_encrypted,
)
from edututor_api.security.pii import hash_identifier, mask_email, mask_name, mask_text
from edututor_api.security.ratelimit import SlidingWindowLimiter

# RFC 6238 Appendix B: SHA-1, seed "12345678901234567890" (ASCII), 8 digits.
_RFC_SECRET = base64.b32encode(b"12345678901234567890").decode("ascii")
_RFC_VECTORS = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]


@pytest.mark.parametrize(("timestamp", "expected"), _RFC_VECTORS)
def test_totp_matches_rfc6238_vectors(timestamp: int, expected: str) -> None:
    assert mfa.totp_at(_RFC_SECRET, timestamp, digits=8) == expected


def test_verify_totp_accepts_current_code_and_clock_drift() -> None:
    secret = mfa.generate_secret()
    now = 1_700_000_000.0
    assert mfa.verify_totp(secret, mfa.totp_at(secret, now), at=now)
    # One step either side is tolerated; two is not.
    assert mfa.verify_totp(secret, mfa.totp_at(secret, now - 30), at=now)
    assert mfa.verify_totp(secret, mfa.totp_at(secret, now + 30), at=now)
    assert not mfa.verify_totp(secret, mfa.totp_at(secret, now + 120), at=now)


def test_verify_totp_rejects_malformed_input() -> None:
    secret = mfa.generate_secret()
    for bad in ("", "abcdef", "12345", "1234567", "12 34 56 78"):
        assert not mfa.verify_totp(secret, bad)


def test_provisioning_uri_is_scannable() -> None:
    secret = mfa.generate_secret()
    uri = mfa.provisioning_uri(secret, account="ada@example.com")
    assert uri.startswith("otpauth://totp/")
    assert f"secret={secret}" in uri
    assert "issuer=iKnow" in uri
    assert "period=30" in uri


def test_recovery_codes_are_unique_and_normalise() -> None:
    codes = mfa.generate_recovery_codes(10)
    assert len(set(codes)) == 10
    assert mfa.normalise_recovery_code(" AB-cde ") == "abcde"


def test_secret_round_trips_and_is_not_stored_in_the_clear() -> None:
    ciphertext = encrypt_secret("hunter2-smtp-password")
    assert ciphertext is not None
    assert is_encrypted(ciphertext)
    assert "hunter2" not in ciphertext
    assert decrypt_secret(ciphertext) == "hunter2-smtp-password"


def test_plaintext_values_pass_through_unchanged() -> None:
    """Environment-sourced secrets have no marker and must survive a round trip."""

    assert decrypt_secret("from-the-environment") == "from-the-environment"
    assert encrypt_secret(None) is None
    assert encrypt_secret("") == ""


def test_encrypting_twice_does_not_double_wrap() -> None:
    once = encrypt_secret("value")
    assert encrypt_secret(once) == once


def test_rotated_key_reports_rather_than_returning_garbage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from edututor_api.config import settings

    ciphertext = encrypt_secret("secret-under-old-key")
    monkeypatch.setattr(settings, "secret_encryption_key", "a-completely-different-key")
    with pytest.raises(SecretDecryptionError):
        decrypt_secret(ciphertext)


def test_masking_keeps_records_recognisable_without_publishing_them() -> None:
    assert mask_email("ada.lovelace@example.com") == "ad**********@example.com"
    assert mask_email("a@b.com") == "a*@b.com"
    assert mask_email("") == ""
    assert mask_name("Ada Lovelace") == "Ada L."
    assert mask_name("Prince") == "Prince"
    assert mask_text("tok_abcdef") == "to********"


def test_hash_identifier_is_stable_and_non_reversible() -> None:
    first = hash_identifier("203.0.113.4")
    assert first == hash_identifier("203.0.113.4")
    assert first != hash_identifier("203.0.113.5")
    assert "203.0.113.4" not in first


def test_sliding_window_limiter_blocks_then_recovers() -> None:
    limiter = SlidingWindowLimiter(limit=3, window_seconds=60)
    for _ in range(3):
        assert limiter.check("ada", now=100.0).allowed
    blocked = limiter.check("ada", now=100.0)
    assert not blocked.allowed
    assert blocked.retry_after_seconds > 0
    # A different key is unaffected, and the window eventually clears.
    assert limiter.check("grace", now=100.0).allowed
    assert limiter.check("ada", now=161.0).allowed


def test_limiter_reset_clears_a_key() -> None:
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60)
    assert limiter.check("ada", now=0.0).allowed
    assert not limiter.check("ada", now=0.0).allowed
    limiter.reset("ada")
    assert limiter.check("ada", now=0.0).allowed
