"""Administration surface.

Everything an operator maintains by hand lives behind ``/admin``: user and
household records, credentials and MFA, the SMTP relay, subscription plans, the
model routing table, and the AI token ledger.

Three rules hold across the package:

* **Admin is a separate role, gated on MFA.** ``dependency.current_admin``
  refuses a session that did not clear a second factor.
* **Every mutation is audited.** ``audit.record`` writes an append-only row with
  masked identifiers — the log is an operational record, not a PII store.
* **PII is masked by default.** Listings return masked contact details; reading
  the real thing is a distinct, separately audited request.
"""

from __future__ import annotations
