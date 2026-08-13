"""Cross-cutting security primitives.

Deliberately dependency-light and framework-free so the admin surface, the auth
surface and the workers can all share them:

* ``crypto``    — symmetric encryption for secrets held at rest (SMTP password,
  TOTP seeds). Nothing sensitive is written to SQLite in the clear.
* ``mfa``       — RFC 6238 TOTP + single-use recovery codes.
* ``pii``       — masking helpers so logs and audit records never carry raw PII.
* ``ratelimit`` — in-process sliding-window limiter for credential endpoints.
"""

from __future__ import annotations
