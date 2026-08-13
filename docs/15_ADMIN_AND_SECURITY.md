# iKnow — Administration & Security

**Date:** 2026-08-13
**Status:** Current. Covers the whole-repo security review and the administration
surface built in response to it.

This document has two halves:

1. **Security review** — what was found across the repo, what was fixed, and what
   is deliberately still open.
2. **Administration guide** — how to run the console: users, credentials, MFA,
   SMTP, subscriptions, model routing, and the AI token ledger.

---

## Part 1 — Security review

Scope: the whole repository as of `e7ea8fd`. Reviewed the FastAPI app, the auth
subsystem, the LLM boundary, the event store, the curriculum loader, the embedded
frontends, and the deployment configuration.

### 1.1 Critical — fixed

**C1. Password-reset tokens were returned to the caller.**
`POST /auth/password-reset/request` returned a usable reset token in the response
body for any address. Anyone who knew a pilot student's or parent's email could
request a token and take the account over — no mailbox access required. The
docstring described this as a demo convenience.

*Fixed:* the token is now emailed and never returned. It is echoed back only when
`EXPOSE_RESET_TOKEN=true`, which the production startup guard (C2) refuses. The
response is byte-identical whether or not the address is registered, so the
endpoint can no longer be used to enumerate accounts, and redeeming a token now
burns every other outstanding token for that user.
`auth/service.py:request_password_reset`, `confirm_password_reset`.

**C2. Production could boot on the default session secret.**
`session_secret` defaulted to `"dev-only-change-me-in-production"` with nothing
checking it. A deployment that forgot the environment variable would sign every
session cookie with a value published in the repo — anyone could mint a cookie
for any user id, including (now) an admin.

*Fixed:* `config.assert_production_config()` runs at startup and refuses to start
when `ENVIRONMENT=production` and the session secret is still a known default,
reset-token exposure is on, or admin MFA is disabled. Outside production the same
checks log a warning so the problem surfaces before a real deploy.

**C3. Session and chat endpoints had no authentication or ownership check.**
`POST /api/session/{id}/turn` and `POST /api/chat/{id}` took a session id and
nothing else. Any unauthenticated caller holding (or guessing) an id could submit
answers as that student, write `AttemptEvent`s under their identity — corrupting
the mastery projection that drives the parent dashboard — and spend provider
tokens. Session ids are unguessable, but that is secrecy, not authorisation, and
the id travels through URLs, logs and proxy access records.

*Fixed:* both routes require a session cookie and check `session.student_id`
against the caller. The chat route reports a foreign session with exactly the
same "expired" fallback as a missing one, so it cannot be used to probe for live
ids. `main.py:_assert_session_owner`.

### 1.2 High — fixed

**H1. The vision endpoint was unauthenticated and unbounded.**
`POST /api/vision` accepted an upload from anyone and forwarded it to a paid
provider — an open bill, and an open channel for sending arbitrary images through
the account. The body was also read fully into memory and then base64-expanded
with no size ceiling.

*Fixed:* authentication required, `MAX_UPLOAD_BYTES` enforced (8 MB default,
returns 413), and the call is metered against the caller at the 5× vision
multiplier.

**H2. No rate limiting on any credential endpoint.**
Login, password reset and (once added) MFA verification could be hammered
indefinitely. `argon2` makes each attempt costly, which limits throughput but is
also a CPU-exhaustion vector.

*Fixed:* `security/ratelimit.py` — a sliding-window limiter keyed on *account and
client together*, so it stops guessing against one account from one source
without letting an attacker lock a victim out by hammering their address.
Successful login clears the bucket.

**H3. Slack error alerts blocked the event loop.**
`_log_error` called the synchronous `httpx.post` from inside async handlers with
a 5-second timeout. Every logged error stalled *every* concurrent request for up
to five seconds — precisely when the server is least able to afford it.

*Fixed:* alerts dispatch as a background task on the running loop.
`main.py:_dispatch_slack_alert`.

**H4. The SMTP health probe blocked the event loop.**
`/api/health` and `/api/health/smtp` called `check_smtp_reachable()` directly,
opening a TCP connection with a 5-second timeout on the event loop. A blackholed
relay would stall the whole process on every health check — including the
load-balancer's.

*Fixed:* the probe runs via `asyncio.to_thread`.

### 1.3 Medium — fixed as part of the admin build

- **M1. No account lifecycle.** There was no way to suspend or delete a user;
  `authenticate_user` had no status concept. Now: `active | suspended |
  deactivated`, enforced at login and on every admin request.
- **M2. Secrets stored in the clear.** The SMTP password sat in `.env` and would
  have gone into SQLite verbatim. Now encrypted at rest (`security/crypto.py`,
  Fernet + PBKDF2-SHA256) and never returned by any read API.
- **M3. No audit trail.** Nothing recorded who changed what. Now every
  administrative mutation and every PII reveal writes an append-only row with
  masked identifiers and scrubbed secrets.
- **M4. Reset tokens survived a password change.** Redeeming one token left
  others live. Now all outstanding tokens are burned together.

### 1.4 Open — needs a product decision, not a code change

**O1. A parent can link any student account by email, without consent.**
`link_child_by_email` (`auth/service.py`) lets any parent-role account attach
itself to any student account purely by knowing the address, which immediately
grants access to that student's rollups, weekly digest, session timings and
course list. Registering a student with an email a parent has already claimed
auto-links them (`register_user`).

For two pilot households this is a reasonable convenience. As a product it is a
straightforward privacy hole: an attacker who registers a parent account and
guesses a student's school address reads their learning record.

**This was left as-is deliberately** — closing it means adding a consent or
invitation flow, which changes how onboarding works and is a product decision,
not a code decision (CLAUDE.md: *"If it feels like a product decision rather than
a code decision — stop and ask"*). The recommended fix when you want it: the
parent's link request creates a *pending* profile, and the student (or an admin)
approves it before any data is visible.

**O2. `localStorage` in `static/index.html` contradicts a stated invariant.**
CLAUDE.md forbids `localStorage`/`sessionStorage` in frontend code paths, but
`index.html` uses it for theme, sidebar state, and `iknow-student-state` (active
course, chat session id, active concept). No credentials or answers are stored,
so the exposure is minor, but either the code or the invariant should change. The
new admin console uses no browser storage at all.

**O3. Data at rest is unencrypted.** `data/users.db` and `data/events.jsonl` hold
PII (names, emails, per-concept learning records) as plain files. Appropriate for
Phase A on a trusted host; needs disk encryption or a managed database before the
NZ-residency posture in the Phase-B target means anything.

**O4. No CSRF tokens.** Cookies are `SameSite=Lax`, which blocks cross-site POST
cookie attachment in every current browser, so this is adequately covered today.
Worth revisiting if the API ever needs `SameSite=None`.

### 1.5 Reviewed and found sound

- **SQL injection:** every query uses parameter binding. The two dynamically
  assembled `WHERE`/`SET` clauses (`auth/service.py:update_student_profile`,
  `admin/service.py:update_user`) build only column names from a fixed literal
  set, with values still bound.
- **Password hashing:** argon2 via passlib, with a dummy verify on the
  unknown-user path to flatten timing.
- **JWT handling:** HS256 with an explicit `algorithms=` list, so the `alg=none`
  and algorithm-confusion families do not apply. Session cookies are `HttpOnly`,
  `SameSite=Lax`, and `Secure` in production. The dependency re-reads the user
  from the database on every request rather than trusting the role in the token.
- **Parent authorisation:** `_assert_parent_of` gates every `/api/parent/*` route
  on a real link, and the rollup models are score-free by construction.
- **XSS:** both existing frontends route interpolated values through
  `escapeHtml`. The admin console goes further and builds its DOM from text
  nodes, so nothing user-controlled is ever parsed as markup.
- **Secrets in git:** none committed; `.env` and `data/` are ignored.

---

## Part 2 — Administration guide

### 2.1 First run

```bash
cd apps/api
uv run python -m edututor_api.scripts.create_admin --email you@example.com
```

Prints a temporary password once. Admin **cannot** be self-registered —
`POST /auth/register` rejects `role=admin`, and so does the service beneath it.
The only other route in is `ADMIN_BOOTSTRAP_EMAIL`, which *promotes an existing
account* and never creates one.

Then sign in at `/`, and open `/admin`. The console will require MFA enrolment
before showing anything.

### 2.2 MFA

TOTP (RFC 6238) implemented in-tree (`security/mfa.py`) and tested against the
RFC's published vectors, so it interoperates with any standard authenticator app.

- Enrolment is two-step: `/auth/mfa/enrol` issues a seed, and MFA only switches
  on once `/auth/mfa/enrol/confirm` sees a working code — you cannot lock
  yourself out with a mistyped seed.
- Ten single-use recovery codes are shown exactly once, stored as argon2 hashes.
- Seeds are encrypted at rest.
- A used time step is recorded, so an intercepted code cannot be replayed within
  its 30-second window.
- Turning MFA off re-checks the password, so a stolen session cannot do it.
- Login becomes two-phase for enrolled accounts: the password step returns
  `{"mfa_required": true}` and a five-minute challenge cookie carrying a distinct
  token scope — it cannot be presented as a session cookie.

`ADMIN_REQUIRE_MFA=true` (default) means the console stays shut until the admin
enrols. Turning it off is refused in production.

### 2.3 The console — `/admin`

| Tab | What it does |
| --- | --- |
| **Overview** | Counts, 30-day AI spend, live SMTP and grading status. |
| **Users** | Search/filter, create, edit role and status, set passwords, reset MFA, assign plans and per-user models, delete. |
| **Plans** | Define subscription plans: price, period, token allowance, child limit, model profile, features. |
| **Models** | Define model profiles and bind them globally, per plan, or per user. |
| **AI usage** | Token spend overall and by user, model, surface and day. |
| **Email** | SMTP relay settings and a live test send. |
| **Audit** | Append-only record of every change and every PII reveal. |

### 2.4 PII handling

- Listings return **masked** contact details (`ad**********@example.com`,
  `Ada L.`). Searching matches the stored value but the response stays masked —
  searching is not a reveal.
- Reading a real address requires `POST /admin/api/users/{id}/reveal` with a
  **stated reason**, which is written to the audit log.
- The audit log itself stores masked identifiers, hashed client IPs, and scrubs a
  denylist of secret-shaped keys — it is an operational record, not a second copy
  of the user table.
- Deleting a user is a real delete (the privacy-request path): profiles,
  subscription, MFA enrolment, reset tokens and course selections all go. Token
  usage rows are **kept but de-identified** (`user_id` nulled) so financial
  history survives without the person.

### 2.5 Subscriptions and quota

Plans carry a `monthly_token_allowance` (0 = unmetered) and `max_children`.
`token_usage.quota_state(user_id)` reports where a user sits in the current
period and whether access should be blocked — either because the subscription is
not in an entitling status or because the allowance is spent. A user with **no**
subscription is unmetered, so an unassigned pilot account is never locked out by
accident.

There is no payment processor and this does not add one. When Stripe eventually
lands, these tables become the local projection of it rather than the truth.

### 2.6 Model routing

A **model profile** bundles the three routing slots the pipeline uses (chat,
rubric-extract, grade) plus temperature, max tokens and per-Mtok prices, so
switching a cohort onto a different model is one atomic choice.

Resolution order, narrowest first:

```
per-user assignment → the user's plan's profile → global assignment → default profile → .env
```

A starter profile is seeded from the running environment on first boot, so the
current configuration is visible in the console rather than implicit in `.env`.

### 2.7 Token metering

`MeteredLLMClient` wraps the LLM boundary and writes one row per provider call.
Attribution (user, surface, operation, pack) travels in a `ContextVar` set once
per request — correct under asyncio concurrency, where a module global would
cross-attribute two students' turns.

Where the provider reports real token counts, those are stored. Where it cannot
(the offline heuristic, or a response with no usage block) a character estimate is
stored and the row is flagged `estimated` — reports show that count separately so
measured and guessed numbers are never silently mixed.

Credits apply the modality multipliers from the credit economy: text 1×,
scholarship 3×, vision 5×, voice 10×, essay 15×.

Metering never breaks a lesson: `record_usage` swallows and logs its own failures.

### 2.8 Configuration

New settings — see `apps/api/.env.example` for the annotated list.

| Variable | Default | Notes |
| --- | --- | --- |
| `SESSION_SECRET` | dev default | **Required in production**; startup refuses the default. |
| `SECRET_ENCRYPTION_KEY` | falls back to `SESSION_SECRET` | Set explicitly to rotate the session secret without re-entering stored secrets. |
| `ADMIN_REQUIRE_MFA` | `true` | Refused in production if off. |
| `EXPOSE_RESET_TOKEN` | `false` | Development only; refused in production. |
| `ADMIN_BOOTSTRAP_EMAIL` | unset | Promotion only, never creates an account. |
| `MAX_UPLOAD_BYTES` | 8 MB | Vision upload ceiling. |

### 2.9 Storage

New tables live in the **same** SQLite file as `users` (`storage/user_db.py`), so
there is one artefact to back up and admin queries can join against `users`
directly: `runtime_settings`, `model_profiles`, `model_assignments`,
`subscription_plans`, `subscriptions`, `token_usage`, `admin_audit_log`,
`user_mfa`, `user_mfa_recovery`.

The `users` table gains `status`, `updated_at`, `last_login_at`,
`suspended_reason`, `mfa_enabled`, and a widened `role` CHECK admitting `admin`.
SQLite cannot alter a CHECK in place, so a pre-existing database is migrated
through the standard copy-and-rename rebuild; fresh databases skip it.

### 2.10 Known limits

- The rate limiter is **in-process**. Correct for Phase A's single container;
  it becomes per-replica if the app is ever scaled out, and should move to Redis
  at that point. It is not a substitute for a reverse-proxy limit.
- Sessions remain in-memory (`main._sessions`), so a restart drops live tutoring
  sessions. Pre-existing behaviour, unchanged.
- Rotating `SECRET_ENCRYPTION_KEY` (or `SESSION_SECRET` when the former is unset)
  makes stored secrets unreadable **by design**. The console reports the SMTP
  password as unset and falls back to the environment rather than sending with a
  password it cannot read; MFA seeds report a clear "an admin must reset MFA for
  this account" instead of an unhelpful "wrong code".
