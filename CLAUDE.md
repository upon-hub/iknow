# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Is

EduTutor AI — a curriculum-aware learning OS for secondary students. Currently **Phase A**: personal-use system for two pilot students (Y11 NCEA L1, Y9 foundation). Not a chatbot. An accountability and progression system that uses AI as the execution layer.

Full context: `docs/00_PROJECT_OVERVIEW.md`, `docs/03_BUILD_ROADMAP.md`.

## Stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLModel, asyncpg
- **Frontend:** Next.js 15 (App Router), Tailwind v4, shadcn/ui, TanStack Query
- **Data:** PostgreSQL 16 + pgvector, Redis 7
- **Messaging:** NATS with JetStream
- **Observability:** OpenTelemetry, Langfuse, Grafana
- **Cloud (Phase A default):** Fly.io (syd) + Supabase (ap-southeast-2) + Upstash Redis + Vercel. **Phase B option:** Azure Container Apps (australiaeast). See `docs/06_CLOUD_DEPLOYMENT_GUIDE.md`.
- **LLM:** Ollama Cloud Pro multi-agent (gpt-oss/llama3.3 for tutoring, qwen3 for classification, deepseek-r1 for hard-case reasoning). Optional fallback chain: Anthropic Claude → OpenAI → Gemini. All routing via `llm/client.py`; config in `config/llm_routing.yaml`

## Build Commands

```bash
# Bring up local stack
cd infra && docker compose up -d

# Backend dev server
cd apps/api && uv run uvicorn edututor_api.main:app --reload --port 8000

# Frontend dev server
cd apps/web && pnpm dev    # localhost:3000

# Migrations (after model changes)
cd apps/api && uv run alembic revision --autogenerate -m "describe change"
cd apps/api && uv run alembic upgrade head

# Tests
cd apps/api && uv run pytest
cd apps/web && pnpm test

# Run a single test
cd apps/api && uv run pytest tests/test_mastery_engine.py::test_name -v

# Lint + typecheck
cd apps/api && uv run ruff check . && uv run mypy .
cd apps/web && pnpm lint && pnpm typecheck

# First-time setup (one-shot)
./scripts/bootstrap.sh

# Reset local DB (destructive)
./scripts/reset_local_db.sh
```

## Architecture

### Three Decoupled Layers

1. **Token/Credit Economy** — billing substrate, modality-metered (text 1×, voice 10×, vision 5×, essay 15×, scholarship-mode 3×)
2. **Interaction Surfaces** — chat, voice, vision, whiteboard. Each emits structured events
3. **Curriculum Packs** — swappable data packages under `packages/curriculum-packs/`. NCEA L1 + CIE 9702/9709 first

### Three Nested Loops

- **Year Plan** → concept sequence from target endpoint + school calendar
- **Weekly Agenda** → chosen by system, rhythm chosen by student
- **Daily Session** → 10–45 min, state machine: `open → anchor → standard practice → transfer challenge → close`

### Mastery Engine (event-sourced)

The mastery model is the core of the product. Events are append-only (`services/event_handlers.py`). Mastery scores are **projections** from the event store, cached in Redis — never source-of-truth. Three-hurdle scoring: Solve (0.3) + Explain (0.4) + Transfer (0.3). Exponential decay with 14-day half-life per concept.

### Credential Schema Engine (`services/credential_schema.py`)

NCEA and NZCE/NZACE are versioned, parallel schemas — not the same thing. Y11 student (Student A) is bound to `ncea_v2024`. Y9 student (Student B) has schema uncertainty flagged explicitly. Four schemas to maintain in parallel: `ncea_v2024`, `ncea_v2028` (transition), `nzce_v2029`, `nzace_v2030`.

### LLM Routing (`llm/client.py`, `llm/routing.py`)

All LLM calls go through `llm/client.py`. Primary provider is **Ollama Cloud Pro** (multi-model API). Role-to-model mapping lives in `config/llm_routing.yaml` — code routes by **task role** (tutor / classifier / marker / hard_case / ingestion_batch), not by model name. Fallback chain: Anthropic → OpenAI → Gemini, triggered only when Ollama is unreachable. Pseudonymise PII (student names, emails, DOB) **before** sending to any LLM — the wrapper handles this. Every call traced through Langfuse. Tracing failure must not block user path (fail open on observability).

**Capacity ceiling:** Ollama Pro = 3 concurrent inference streams. Phase A workload (2 students) leaves 1 slot of headroom. When concurrent active sessions ≥ 3 sustained, upgrade Ollama tier or activate Anthropic for overflow.

## Code Conventions

- Python: ruff lint, mypy strict, all type hints mandatory
- Domain models (Pydantic v2) in `models/domain/`. DB models (SQLModel) in `models/db/`. Separate classes + mappers — never dual-purpose
- Async-first throughout the API. No sync DB drivers
- Tests co-located: `foo.py` + `test_foo.py`. pytest, not unittest
- TypeScript: strict mode. No `any`. Use `unknown` + type guards
- Migrations must be reversible. Down-migrations tested in CI

## Domain Invariants — Do Not Violate

- **Mastery score is never shown to students.** Internal-only. Parent display is categorical: "Owned", "Consolidating", "At Risk"
- **Parent dashboards show weekly rollups only.** Never per-session data
- **"Owned" gate:** score ≥ 0.85 AND ≥ 5 attempts AND ≥ 2 surfaces AND ≥ 7 days since first seen AND passed spaced retest
- **Door state machine:** `watching | deprioritised | ruled_out`. All transitions logged with timestamp + reason
- **Recompute cadence:** on-event (immediate) + Saturday 06:00 NZT cron (trajectory)
- **Feasibility check at onboarding refuses over-optimistic plans.** Default pessimistic

## Forbidden Patterns

- No gamification beyond streak + 1 free skip/week. No XP, no leaderboards, no dopamine loops — deliberate product decision
- No sync ORM. All DB access async
- No direct provider SDK imports in business logic. Route through `llm/client.py`
- No raw student PII in LLM prompts (names, emails, DOB). Pseudonymise via `llm/client.py` before send — Ollama Cloud inference is on partner GPU clouds outside Sydney
- Do not reproduce student responses verbatim in parent-facing output
- Do not treat NCEA and NZCE as the same credential schema
- No `localStorage` or `sessionStorage` in any frontend artifact code paths

## Subagents (`.claude/agents/`)

**`curriculum-validator`** — validates extracted curriculum concept YAMLs against authoritative source documents. Read-only. Spawn when concepts have been extracted but not yet verified.

**`mastery-engine-debugger`** — diagnoses unexpected mastery state transitions by replaying the event store deterministically. Read-only. Spawn when a concept unexpectedly enters "Owned" or "At Risk".

## Git Etiquette

- Branch naming: `phase{N}/{short-desc}` e.g. `phase1/wave-concept-graph`
- Commits: Conventional Commits format (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`)
- Each phase exit-criterion lands as one PR before merge to main
- Never commit directly to main

## What's Out of Scope for Phase A

Voice/vision/whiteboard surfaces, mobile app, multi-tenant isolation, Stripe, authentication beyond simple passwordless, internationalisation, A/B testing, marketing pages. Do not add these.

## When in Doubt

- Architecture decisions: `docs/02_TECHNICAL_ARCHITECTURE.md`
- Locked decisions: `docs/00_PROJECT_OVERVIEW.md` (Decision Log)
- If it feels like a product decision rather than a code decision — stop and ask
