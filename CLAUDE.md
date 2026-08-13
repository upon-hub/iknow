# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Is

EduTutor AI — a curriculum-aware learning OS for secondary students. Currently **Phase A**: personal-use system for two pilot students (Y11 NCEA L1, Y9 foundation). Not a chatbot. An accountability and progression system that uses AI as the execution layer.

Full context: `docs/00_PROJECT_OVERVIEW.md`, `docs/03_BUILD_ROADMAP.md`. **Current build status: `docs/07_PROGRESS.md`.**

## Stack

> **Two layers — do not confuse them:**
> - **Built now (Phase A, zero-infra):** what actually runs today.
> - **Target (Phase B, productisation):** the locked vision; *not yet built*. Don't
>   assume these exist — check `docs/07_PROGRESS.md`.

**Built now (current):**
- **Backend:** Python 3.12, FastAPI, Pydantic v2 (managed with `uv`)
- **Event store:** append-only JSONL file (`storage/event_store.py`) — async interface, asyncpg-swappable later
- **User store:** SQLite via aiosqlite (`storage/user_db.py`) — users, auth, MFA, admin, billing, usage tables all in one file
- **Frontend:** single embedded HTML page served by FastAPI (`static/index.html`) — no build step; admin console at `static/admin.html`
- **LLM:** Anthropic via `llm/client.py`; offline heuristic grader (`llm/heuristic.py`) when no key; every call metered through `llm/metering.py`
- **Deploy:** one Docker container, `docker-compose.yml`; scripts in `scripts/`

**Target (Phase B — not built; do not assume present):**
- SQLModel + asyncpg + PostgreSQL 16 + pgvector (replaces JSONL store)
- Redis 7, NATS/JetStream, OpenTelemetry + Langfuse + Grafana
- Next.js 15 frontend (replaces embedded HTML)
- Azure Container Apps, AU-East (Sydney) for NZ data residency
- LLM fallback: OpenAI, Gemini

## Build Commands

```bash
# All backend work happens in apps/api with uv.
cd apps/api && uv sync --extra dev

# Run the app (API + embedded demo UI) — http://localhost:8000
uv run uvicorn edututor_api.main:app --reload --port 8000

# Run a full session in the terminal (offline, no key)
uv run python -m edututor_api.run_session --demo

# Generate the weekly parent digest (Saturday cron worker)
uv run python -m edututor_api.workers.digest_cron --stdout

# Create or promote the first administrator (admin console lives at /admin)
uv run python -m edututor_api.scripts.create_admin --email you@example.com

# Marking reliability eval (needs real NZQA data + ANTHROPIC_API_KEY — see docs/09)
uv run python -m edututor_api.services.marking_eval ncea_l1_physics_waves

# Tests / lint / typecheck (local quality gate)
uv run pytest
uv run pytest tests/test_mastery_engine.py -v      # a single test file
uv run ruff check . && uv run mypy .

# Containerised run (any host)
docker compose up --build                          # from repo root

# Deploy: see docs/08_DEPLOYMENT.md (local Ubuntu / DigitalOcean / Azure)
```

> No `infra/` stack, `bootstrap.sh`, `alembic`, or `pnpm`/`apps/web` exist yet — those
> belong to the Phase-B target stack above. Phase A is deliberately zero-infrastructure.

## Architecture

### Three Decoupled Layers

1. **Token/Credit Economy** — billing substrate, modality-metered (text 1×, voice 10×, vision 5×, essay 15×, scholarship-mode 3×)
2. **Interaction Surfaces** — chat, voice, vision, whiteboard. Each emits structured events
3. **Curriculum Packs** — swappable data packages under `packages/curriculum-packs/`. NCEA L1 + CIE 9702/9709 first

### Three Nested Loops

- **Year Plan** → concept sequence from target endpoint + school calendar
- **Weekly Agenda** → chosen by system, rhythm chosen by student
- **Daily Session** → 10–45 min, state machine: `open → anchor → standard practice → transfer challenge → close`

### Mastery Engine (event-sourced) — **built**

The mastery model is the core of the product. Events are append-only (written via `services/session_orchestrator.py` to `storage/event_store.py`). Mastery scores are **projections** computed on read from the event store (`services/mastery_engine.py`) — never source-of-truth, and currently never cached (no Redis yet; recompute-on-read keeps the invariant trivially). Three-hurdle scoring: Solve (0.3) + Explain (0.4) + Transfer (0.3). Exponential decay with 14-day half-life per concept.

### Credential Schema Engine — **Phase B (not built)**

Planned `services/credential_schema.py`. NCEA and NZCE/NZACE are versioned, parallel schemas — not the same thing. Y11 student (Student A) → `ncea_v2024`. Y9 student (Student B) has schema uncertainty flagged explicitly. Four schemas to maintain in parallel: `ncea_v2024`, `ncea_v2028` (transition), `nzce_v2029`, `nzace_v2030`. Note: the 2024 reform already expired standalone L1 Physics (see `docs/09_NZQA_DATA_KIT.md`).

### Administration Surface (`admin/`) — **built**

Operator-facing console at `/admin`, API under `/admin/api`. Covers users
(student/parent/admin), credentials, MFA, SMTP, subscription plans and quota,
model routing, and the AI token ledger. Full guide + the security review that
drove it: `docs/15_ADMIN_AND_SECURITY.md`.

Three rules hold across the package and must not be relaxed:
- **Admin is gated on MFA.** `admin/dependency.current_admin` requires role +
  active status + a session established behind a second factor. Admin is never
  self-assignable — only another admin or `scripts/create_admin.py` grants it.
- **Every mutation is audited.** `admin/audit.record` writes an append-only row
  with masked identifiers; secrets are scrubbed by denylist.
- **PII is masked by default.** Listings return masked contact details; reading
  the real address is a distinct endpoint that demands a reason and is audited.

Supporting modules: `security/` (crypto, mfa, pii, ratelimit),
`services/runtime_config.py` (SMTP + model profiles, DB overrides env),
`services/subscriptions.py`, `services/token_usage.py`.

### LLM Boundary (`llm/client.py`) — **built**

All LLM calls go through `llm/client.py` (the only module allowed to import a provider SDK). `AnthropicClient` for live calls; `StubLLMClient` / `HeuristicLLMClient` for offline tests and demos; `provider.py` chooses based on whether a key is set. *Phase B:* multi-provider routing and Langfuse tracing (fail-open on observability).

## Code Conventions

- Python: ruff lint, mypy strict, all type hints mandatory — run the local quality gate before commits; GitHub Actions CI is intentionally disabled
- Domain models (Pydantic v2) live in `models/domain/`. *Phase B:* DB models (SQLModel) in `models/db/`, separate classes + mappers (never dual-purpose)
- Async-first throughout the API. No sync DB drivers
- Tests co-located under `tests/`: `foo.py` + `test_foo.py`. pytest, not unittest
- *Phase B (when the frontend/DB land):* TypeScript strict (no `any`); reversible migrations, down-migrations tested in CI

## Domain Invariants — Do Not Violate

- **Mastery score is never shown to students.** Internal-only. Parent display is categorical: "Owned", "Consolidating", "At Risk"
- **Parent dashboards show weekly rollups only.** Never per-session data
- **"Owned" gate:** score ≥ 0.85 AND ≥ 5 attempts AND ≥ 2 surfaces AND ≥ 7 days since first seen AND passed spaced retest
- **Door state machine:** `watching | deprioritised | ruled_out`. All transitions logged with timestamp + reason
- **Recompute cadence:** on-event (immediate) + Saturday 06:00 NZT cron (trajectory)
- **Feasibility check at onboarding refuses over-optimistic plans.** Default pessimistic
- **A tutoring session belongs to one student.** Every session/chat route checks the owner; a session id is not a credential
- **Admin PII reads are masked by default** and any reveal is audited with a stated reason
- **Password reset tokens are never returned by the API** outside an explicit dev flag (refused in production)

## Forbidden Patterns

- No gamification beyond streak + 1 free skip/week. No XP, no leaderboards, no dopamine loops — deliberate product decision
- No sync ORM. All DB access async
- No direct provider SDK imports in business logic. Route through `llm/client.py`
- Do not reproduce student responses verbatim in parent-facing output
- Do not treat NCEA and NZCE as the same credential schema
- No `localStorage` or `sessionStorage` in any frontend artifact code paths

## Subagents (planned — `.claude/agents/` not yet created)

These are designs to create when needed (see `docs/05_CLAUDE_CODE_GUIDE.md` for the definitions), not existing agents:

**`curriculum-validator`** — validates extracted curriculum concept YAMLs against authoritative source documents. Read-only. Spawn when concepts have been extracted but not yet verified.

**`mastery-engine-debugger`** — diagnoses unexpected mastery state transitions by replaying the event store deterministically. Read-only. Spawn when a concept unexpectedly enters "Owned" or "At Risk".

## Git Etiquette

- Branch naming: `phase{N}/{short-desc}` e.g. `phase1/wave-concept-graph`
- Commits: Conventional Commits format (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`)
- Each phase exit-criterion lands as one PR before merge to main
- Never commit directly to main unless explicitly doing operational cleanup on this private repo

## What's Out of Scope for Phase A

Voice/vision/whiteboard surfaces, mobile app, multi-tenant isolation, Stripe, authentication beyond simple passwordless, internationalisation, A/B testing, marketing pages. Do not add these.

## When in Doubt

- Current build status / what's actually built: `docs/07_PROGRESS.md`
- Admin console, security posture, PII handling: `docs/15_ADMIN_AND_SECURITY.md`
- Strategy & value position: `docs/06_VALUE_VIABILITY_ASSESSMENT.md`
- Deployment: `docs/08_DEPLOYMENT.md`
- Locked decisions: `docs/00_PROJECT_OVERVIEW.md` (Decision Log)
- If it feels like a product decision rather than a code decision — stop and ask

> Note: `docs/01_PRODUCT_STRATEGY.md` and `docs/02_TECHNICAL_ARCHITECTURE.md` are
> referenced in older docs but were never written. Use `06`/`07` instead.
