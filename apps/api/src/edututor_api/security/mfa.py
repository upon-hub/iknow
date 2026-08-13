"""TOTP multi-factor auth (RFC 6238) and single-use recovery codes.

Implemented against the RFC rather than pulling a dependency: the algorithm is
thirty lines of HMAC, and keeping it in-tree means the offline test suite covers
it with published test vectors.

Verification accepts one step either side of "now" (±30 s) to absorb clock skew.
Codes are compared in constant time.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

# RFC 6238 defaults; also what every authenticator app assumes.
TOTP_STEP_SECONDS = 30
TOTP_DIGITS = 6
TOTP_WINDOW = 1  # accept the previous and next step as well as the current one

RECOVERY_CODE_COUNT = 10
_RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alike glyphs


def generate_secret(num_bytes: int = 20) -> str:
    """Return a fresh base32 TOTP seed (160 bits, per RFC 4226 §4)."""

    return base64.b32encode(secrets.token_bytes(num_bytes)).decode("ascii").rstrip("=")


def _decode_secret(secret: str) -> bytes:
    padded = secret.strip().replace(" ", "").upper()
    padded += "=" * (-len(padded) % 8)
    return base64.b32decode(padded, casefold=True)


def totp_at(secret: str, timestamp: float, *, digits: int = TOTP_DIGITS) -> str:
    """Compute the TOTP code for ``secret`` at a point in time."""

    counter = int(timestamp) // TOTP_STEP_SECONDS
    digest = hmac.new(_decode_secret(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    (truncated,) = struct.unpack(">I", digest[offset : offset + 4])
    code = (truncated & 0x7FFFFFFF) % (10**digits)
    return str(code).zfill(digits)


def verify_totp(
    secret: str,
    code: str,
    *,
    at: float | None = None,
    window: int = TOTP_WINDOW,
) -> bool:
    """Constant-time check of a user-supplied TOTP code."""

    candidate = (code or "").strip().replace(" ", "")
    if not candidate.isdigit() or len(candidate) != TOTP_DIGITS:
        return False
    now = time.time() if at is None else at
    matched = False
    for drift in range(-window, window + 1):
        expected = totp_at(secret, now + drift * TOTP_STEP_SECONDS)
        # Compare every candidate (no early exit) to keep timing flat.
        matched |= hmac.compare_digest(expected, candidate)
    return matched


def provisioning_uri(secret: str, *, account: str, issuer: str = "iKnow") -> str:
    """``otpauth://`` URI for authenticator-app enrolment (QR payload)."""

    label = quote(f"{issuer}:{account}", safe="")
    return (
        f"otpauth://totp/{label}"
        f"?secret={secret}&issuer={quote(issuer, safe='')}"
        f"&algorithm=SHA1&digits={TOTP_DIGITS}&period={TOTP_STEP_SECONDS}"
    )


def generate_recovery_codes(count: int = RECOVERY_CODE_COUNT) -> list[str]:
    """Human-transcribable one-time codes, shown once at enrolment."""

    codes = []
    for _ in range(count):
        raw = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
    return codes


def normalise_recovery_code(code: str) -> str:
    """Canonical form for comparison: lowercase, dashes and spaces stripped."""

    return (code or "").strip().lower().replace("-", "").replace(" ", "")
