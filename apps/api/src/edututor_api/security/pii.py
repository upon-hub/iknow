"""PII masking.

Two rules drive this module:

* the audit log and the application log are operational records, so they carry
  masked identifiers only — never a raw email, name, or answer text;
* an admin listing users legitimately needs to read contact details, so the API
  masks by default and unmasks only on an explicit, separately audited request.

Masking is deterministic (no salt) so an operator can still correlate rows.
"""

from __future__ import annotations

import hashlib


def mask_email(email: str | None) -> str:
    """``ada.lovelace@example.com`` -> ``ad**********@example.com``."""

    if not email:
        return ""
    local, _, domain = email.partition("@")
    if not domain:
        return mask_text(email)
    keep = 2 if len(local) > 3 else 1
    return f"{local[:keep]}{'*' * max(1, len(local) - keep)}@{domain}"


def mask_name(name: str | None) -> str:
    """``Ada Lovelace`` -> ``Ada L.`` — enough to recognise, not to publish."""

    if not name:
        return ""
    parts = [p for p in name.strip().split() if p]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} {parts[-1][0]}."


def mask_text(value: str | None, *, keep: int = 2) -> str:
    """Generic masker for short opaque strings (tokens, ids in log lines)."""

    if not value:
        return ""
    if len(value) <= keep:
        return "*" * len(value)
    return f"{value[:keep]}{'*' * (len(value) - keep)}"


def hash_identifier(value: str | None, *, length: int = 12) -> str:
    """Stable, non-reversible id for correlating log rows (e.g. client IPs).

    Not a security boundary on its own — the input space for an IP is small — but
    it keeps raw addresses out of records that get shared or exported.
    """

    if not value:
        return ""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]
