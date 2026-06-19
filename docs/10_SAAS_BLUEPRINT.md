# iKnow — SaaS Productisation Blueprint

**Status:** Plan only. No product code written yet — this is the map we agree on before building.
**Decision (locked this session):** Build a **real SaaS** (strangers register, log in, choose
subjects, get metered/billed), delivered **smallest-real-step-first** with the full blueprint
visible so every step fits the end goal.
**Date:** 2026-06-19.

---

## 0. Honest starting point — what exists vs. what's missing

What is **real** today (working backend, not mocked):
- Grading pipeline (offline-heuristic + live-Claude), mastery engine (3-hurdle, decay, Owned
  gate), append-only event store, session state machine, weekly rollup + digest *rendering*.

What is **missing / faked** (everything that makes it a product people use):

| Capability you named | Today | Phase it lands |
|---|---|---|
| Registration / accounts | ❌ hardcoded `student_a` | **S1–S2** |
| Login / sessions / tokens | ❌ none (UI toggle is cosmetic) | **S1** |
| Roles & access (student vs parent vs admin) | ❌ not enforced | **S1–S2** |
| Real database | ❌ single JSONL file | **S1** |
| Student profile + onboarding wizard | ❌ none | **S2** |
| Subject / level / paper / course chooser | ❌ one hardcoded "Waves" | **S3** |
| Family / parent↔child linking | ❌ none | **S2** |
| Working email (SMTP) for digest + verification | ❌ rendered, never sent | **S4** |
| AI credit / token usage metering | ❌ vision only | **S5** |
| Billing / subscription (Stripe) | ❌ none | **S6** |
| Per-user theme / config / schedule | ❌ none | **S7** |
| Admin console | ❌ none | grows across S2–S7 |

The engine is sound. **We are building the platform around it.** None of the real engine logic
gets thrown away — it gets wrapped in accounts, data, and access control.

---

## 1. Target architecture (where we're heading)

```
                    ┌─────────────────────────────────────────────┐
  Browser           │  Frontend (served by API now; Next.js later) │
  (student/parent/  │  - /login /register /onboard /app /parent     │
   admin)           │  - role-aware: each user sees only their UI   │
                    └───────────────┬─────────────────────────────┘
                                    │ HTTPS + session cookie / JWT
                    ┌───────────────▼─────────────────────────────┐
                    │  FastAPI backend (one service)                │
                    │  ┌─────────────┐  ┌──────────────────────┐   │
   auth/users  ───► │  │ auth module │  │ existing ENGINE       │   │
   profiles    ───► │  │ (sessions,  │  │ (grading, mastery,    │   │
   subjects    ───► │  │  roles,     │  │  rollup, sessions)    │   │
   credits     ───► │  │  RBAC)      │  │  — unchanged logic    │   │
   billing     ───► │  └─────────────┘  └──────────────────────┘   │
                    │           │                  │                │
                    └───────────┼──────────────────┼───────────────┘
                                ▼                  ▼
                    ┌──────────────────┐   ┌──────────────────────┐
                    │ PostgreSQL        │   │ External services     │
                    │ (users, families, │   │ - Anthropic (Claude)  │
                    │  enrolments,      │   │ - SMTP / email API    │
                    │  events, credits, │   │ - Stripe (billing)    │
                    │  subscriptions)   │   │                       │
                    └──────────────────┘   └──────────────────────┘
```

**Key principle:** the **event store stays event-sourced**, just moves from JSONL file →
Postgres table. The interface is already async, so the engine code barely changes. Everything
new (auth, profiles, subjects, credits, billing) is **additive** around it.

### Roles
- **student** — does sessions; never sees score or billing.
- **parent / guardian** — sees their children's rollups; manages subscription; never sees raw
  answers.
- **admin (you)** — manages everything; sees usage, credits, system config.

---

## 2. Tech decisions (locked for the SaaS build)

| Concern | Choice | Why |
|---|---|---|
| Database | **PostgreSQL** (managed: Fly Postgres / Neon / Supabase) | The locked Phase-B target; relational fits users/families/billing. |
| DB access | **SQLModel + asyncpg + Alembic migrations** | Already the documented target; async-first; reversible migrations. |
| Auth | **Session cookies + password hash (argon2)**, email verification | Simplest *secure* option; JWT only if/when we add mobile/API clients. |
| Passwords | argon2id via `passlib` | Industry standard. |
| Email | **SMTP via env config** (works with Gmail/SES/Postmark) | No vendor lock; swappable. |
| Billing | **Stripe Checkout + webhooks** | Standard; offloads PCI/compliance. |
| AI metering | **credits ledger table** (debit per call by modality) | Matches the token-economy design already in the docs. |
| Frontend | **Keep server-rendered HTML for S1–S4**, move to **Next.js** only when UX complexity demands | Don't pay the SPA tax until accounts/wizards justify it. |
| Secrets | Fly secrets / env vars; never in repo | Already how `ANTHROPIC_API_KEY` works. |

> We are NOT adding Redis/NATS/pgvector yet — only when a concrete need appears (caching,
> async jobs, semantic search). Avoids premature infrastructure.

---

## 3. The increments (smallest-real-step-first)

Each step is **independently shippable, testable, and deployable** to `iknownz.fly.dev`. We
agree on each before building. Rough effort = relative size, not calendar promises.

### ⭐ S1 — Foundations: Database + Auth + Roles  *(the unavoidable first step)*
**Goal:** real accounts replace hardcoded `student_a`. You can register, log in, log out; the
student/parent split becomes *real access control*, not a CSS toggle.
- Add Postgres; move the event store from JSONL → a Postgres `events` table (engine logic
  unchanged — just a new `EventStore` implementation behind the same async interface).
- Alembic migrations (first migration = users + events).
- `users` table (id, email, password_hash, role, created_at, verified).
- Session-cookie login; logout; "remember me".
- Route guards: student routes vs parent routes vs admin routes.
- Seed your two real kids + your parent account.
**Done when:** you log in as parent on your phone and as your kid on their laptop, and the kid
*cannot* reach the parent view. Data survives restarts in Postgres.
**Risk/size:** Medium-large (it's the foundation everything else sits on).

### S2 — Profiles, Families, Onboarding
**Goal:** model real people and relationships; a guided setup.
- `students`, `guardians`, `family` (parent↔child links), `guardian_student` access table.
- Onboarding wizard: parent creates family → adds child → child sets display name/year level.
- Profile pages; parent dashboard lists *all their children*.
**Done when:** you onboard a new family from scratch through the UI, no DB poking.

### S3 — Curriculum: Subjects / Levels / Papers / Concept selection
**Goal:** stop hardcoding "Waves". Real catalogue + per-student enrolment.
- `subjects`, `levels` (NCEA L1/L2/L3…), `papers`, `concepts` (already have pack format).
- Enrolment: a student is enrolled in subjects/papers; sessions draw from those.
- Subject/level chooser wizard (the "course choose wizard" you asked for).
- Ingest 1–2 *real* curriculum packs (ties into `docs/09_NZQA_DATA_KIT.md`).
**Done when:** a student picks "NCEA L1 Science → Waves" and practises only that.

### S4 — Email (SMTP): verification + weekly digest delivery
**Goal:** the digest actually arrives; accounts are verified.
- SMTP config via env; email-verification on register; password reset.
- Wire the existing digest renderer → actually send Saturday emails to guardians.
**Done when:** you receive a real Saturday digest email; new users verify by email.

### S5 — AI credit / usage metering
**Goal:** every Claude call is metered; usage is visible; limits enforceable.
- `credit_ledger` (debit per call, by modality: text 1× / essay 15× etc. — already designed).
- Per-family balance; soft + hard caps; "out of credits" UX.
- Admin view of usage and cost.
**Done when:** a session debits credits; hitting the cap blocks gracefully; you see spend.

### S6 — Billing (Stripe subscriptions)
**Goal:** strangers can pay → become paying customers.
- Stripe Checkout for a monthly plan; webhook → grant credits / set subscription state.
- Plan tiers; manage/cancel; dunning basics.
**Done when:** a test card subscribes, gets credits, and access reflects subscription status.

### S7 — Personalisation & Admin polish
**Goal:** the "individual theme / schedule / config" items.
- Per-user theme + preferences; per-student session schedule / digest timing config.
- Admin console: users, families, credits, system config, recompute triggers.
**Done when:** a parent sets digest day/time and theme; you manage everything from admin.

---

## 4. Sequence & dependency map

```
S1 (DB+Auth+Roles)  ──►  S2 (Profiles/Families)  ──►  S3 (Subjects/Enrolment)
        │                         │                          │
        │                         └──► S4 (Email) ───────────┤
        │                                                    │
        └──► S5 (Credits) ──► S6 (Billing) ──► S7 (Theme/Admin/Config)
```
- **S1 unblocks everything** — nothing real is possible without DB + identity.
- S4 (email) needs S2 (who to email). S6 (billing) needs S5 (what credits to grant).
- S3 (subjects) can progress in parallel with S4/S5 once S2 lands.

---

## 5. What stays, what changes

**Stays (the moat — untouched logic):** grading pipeline, mastery engine, Owned gate, rollup,
digest renderer, three-hurdle model, all domain invariants (score hidden from students, parent
sees categories only, append-only events).

**Changes:** storage (JSONL → Postgres), identity (hardcoded → accounts), access (toggle →
RBAC), entry points (one demo page → role-aware app), and a stack of *new* additive modules
(auth, profiles, subjects, email, credits, billing, admin).

---

## 6. Cost & operational reality (ballpark, NZ)

- **Now → S4:** Fly app + Fly Postgres (~US$5–15/mo) + Anthropic usage. Still tiny.
- **S5–S6:** Stripe (no fixed fee; % per txn), transactional email (free tier → ~US$10/mo),
  Postgres a bit larger. Order of tens of dollars/month until real volume.
- **Real cost driver remains** curriculum content + trust, per the value assessment (`docs/06`).

---

## 7. Cross-cutting from day one (so we don't retrofit)

- **Security:** argon2 passwords, httponly/secure cookies, CSRF on mutations, rate-limit auth,
  secrets only in env. Minors' data → NZ Privacy Act care (data residency already AU/Sydney).
- **Migrations:** every schema change is an Alembic migration, reversible, run in CI.
- **Tests:** each step ships with tests; CI gate (ruff+mypy+pytest) stays green; auto-deploy
  on merge to main continues.
- **No secret leakage to students:** RBAC tested explicitly (a student token cannot hit a
  parent/admin endpoint).

---

## 8. Decision needed before S1 build

1. **Postgres host:** Fly Postgres (same platform, simplest) — recommended — vs Neon/Supabase
   (more dashboard, generous free tier). *Default: Fly Postgres.*
2. **Frontend approach for S1:** keep server-rendered HTML pages (fast, simple) vs jump to
   Next.js now. *Default: stay HTML through S4, reassess.*
3. **Auth style:** session cookies (recommended for a web app) vs JWT. *Default: cookies.*

Once these three are confirmed, S1 is fully specified and I start building it as one reviewable
PR: **Postgres + Alembic + users + login/logout + role guards + migrate the event store**, with
your two kids + your parent account seeded.
