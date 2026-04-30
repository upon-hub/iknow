# EduTutor AI — Claude Code Guide

**Purpose:** Practical patterns for using Claude Code as the primary build tool on this project. Tuned to solo development with limited evening/weekend time.
**Last verified:** 2026-04-29.

---

## Why Claude Code for This Build

Solo build, 16-week schedule, evenings/weekends. The arithmetic is brutal: roughly 200–300 working hours total. Claude Code is the multiplier that makes the schedule plausible.

What Claude Code does well for this specific project:
- Scaffolding curriculum ingestion pipelines from messy NZQA / CIE source PDFs.
- Implementing Pydantic / SQLModel domain types from architecture decisions written in plain English in `02_TECHNICAL_ARCHITECTURE.md`.
- Generating Alembic migrations from model changes.
- Writing pytest fixtures for the mastery engine state machine.
- Translating NZQA marking schedules into rubric extraction prompts.
- Refactoring across the monorepo when contracts change.

What it does badly:
- Pedagogical judgement — *you* decide whether a Socratic prompt is good. Claude Code can iterate prompts; it cannot tell you if the tutoring loop "feels right" for a Y11 student.
- Strategic decisions — door state machine, mastery thresholds, decay constants. These are product decisions, not code decisions.
- Curriculum domain truth — Claude Code can generate concept graphs but cannot verify them against actual NZQA standards. Manual review required.

---

## Install

```bash
npm install -g @anthropic-ai/claude-code
claude --version              # verify
claude /login                 # authenticate
```

Alternative (recommended for this project): native installer per `https://docs.claude.com/en/docs/claude-code`.

Authenticate with your Max plan or API key. **Recommendation: Max plan** — for this build, predictable monthly cost beats per-token billing surprises.

---

## Model Selection Strategy for This Project

As of April 2026, Opus 4.7 is the default flagship (1M context). The model selection matters because it directly affects monthly cost.

### Recommended setup for this project

```bash
# Default model: opusplan (hybrid — Opus for planning, Sonnet for execution)
claude --model opusplan
```

Or set permanently in `.claude/settings.json` (project-local):

```json
{
  "model": "opusplan",
  "effort": "high"
}
```

### When to switch model mid-session

| Task | Model | Why |
|---|---|---|
| Architecture / design discussion | `opus` with `/effort xhigh` | Genuine reasoning required |
| Curriculum graph design (subjective tradeoffs) | `opus` | Pedagogical judgement matters |
| Routine refactor / migration / test generation | `sonnet` | Sufficient quality, 5x cheaper |
| Bulk generation (e.g. 50 concept files from NZQA spec) | `haiku` | Speed + cost; manual review after |
| Debugging cryptic errors | `opus` with `ultrathink` keyword in prompt | Hard problems benefit from deep reasoning |

**Cost arithmetic:** A typical 60-minute build session on this project consumes 80K–200K input tokens (codebase context + curriculum source) and 20K–60K output. Opus runs $0.80–$2.50/session; Sonnet $0.20–$0.60; Haiku ~$0.10. At 4 sessions/week, opusplan averaged across the build is reasonable.

---

## Project CLAUDE.md

Place at repo root. This is the persistent context Claude Code loads at every session start.

```markdown
# EduTutor AI — Claude Code Project Context

## What this project is
A curriculum-aware learning OS for secondary students. Currently Phase A:
personal-use system for two pilot students (Y11 NCEA L1, Y9 foundation).
See docs/00_PROJECT_OVERVIEW.md and docs/03_BUILD_ROADMAP.md for full context.

## Stack
- Backend: Python 3.12, FastAPI, Pydantic v2, SQLModel, asyncpg
- Frontend: Next.js 15 (App Router), Tailwind v4, shadcn/ui, TanStack Query
- Data: PostgreSQL 16 + pgvector, Redis 7
- Messaging: NATS with JetStream
- Observability: OpenTelemetry, Langfuse, Grafana
- Cloud: Azure Container Apps, AU-East (Sydney) for NZ data residency
- LLM: Anthropic primary (Sonnet for tutoring, Haiku for classification, Opus for hard cases)
  Fallback: OpenAI GPT-5, Google Gemini-3

## Conventions
- Python: ruff for lint, mypy strict, type hints mandatory.
- Domain models: Pydantic v2 in `models/domain/`. DB models: SQLModel in `models/db/`.
  Keep them separate; use mappers, not single-class dual-purpose models.
- Async-first throughout the API. No sync DB drivers.
- Event sourcing for mastery state. Append-only event store.
  Mastery scores are projections, never source-of-truth.
- LLM calls always go through `llm/client.py` wrapper. Direct anthropic import is forbidden.
- Every LLM call traced through Langfuse. Tracing failure must not block the user path
  (fail open on observability).
- TypeScript: strict mode. No `any`. Use `unknown` + type guards.
- Tests co-located: `foo.py` + `test_foo.py`. Pytest, not unittest.
- Migrations always reversible. Down-migrations tested in CI.

## Domain rules (these are product invariants — do not violate)
- Mastery score is NEVER shown to students. It is internal-only.
  Parent-facing display is categorical only ("Owned", "Consolidating", "At Risk").
- Parent dashboards show weekly rollups only. NEVER per-session data.
- Three-hurdle mastery model: Solve (0.3) + Explain (0.4) + Transfer (0.3).
  Concept "Owned" requires score >=0.85 AND >=5 attempts AND >=2 surfaces
  AND >=7 days since first seen AND passed spaced retest.
- Mastery decay: exponential, half-life 14 days (tunable per concept).
- Feasibility check at onboarding refuses over-optimistic plans. Default pessimistic.
- Door state machine: watching | deprioritised | ruled_out. All transitions logged.
- Status recompute: on-event (immediate) + Saturday 06:00 NZT cron (trajectory).

## Forbidden patterns
- Do NOT add gamification beyond streak + 1 free skip per week. No XP, no leaderboards,
  no dopamine loops. This is deliberate.
- Do NOT introduce a sync ORM. All DB access async.
- Do NOT bypass the LLM client wrapper. No direct provider SDKs in business logic.
- Do NOT reproduce student responses verbatim in parent-facing output.
- Do NOT treat NCEA and NZCE as the same credential schema. They are versioned and
  parallel. See `services/credential_schema.py`.
- Do NOT use `localStorage` or `sessionStorage` in any frontend artifact code paths.

## When in doubt
- Check docs/02_TECHNICAL_ARCHITECTURE.md for architectural rules.
- Check docs/00_PROJECT_OVERVIEW.md decision log for "we decided this earlier".
- If something feels like a product decision (not a code decision), STOP and ask.

## Build commands
- API dev: `cd apps/api && uv run uvicorn edututor_api.main:app --reload --port 8000`
- Web dev: `cd apps/web && pnpm dev`
- Migrations: `cd apps/api && uv run alembic revision --autogenerate -m "msg"`
- Tests: `cd apps/api && uv run pytest`  /  `cd apps/web && pnpm test`
- Lint: `uv run ruff check . && uv run mypy .`  /  `pnpm lint && pnpm typecheck`

## Git etiquette
- Branch naming: `phase{N}/{short-desc}` e.g. `phase1/wave-concept-graph`
- Commits: Conventional Commits format (feat:, fix:, refactor:, docs:, test:, chore:)
- Each phase exit-criterion lands as one PR, reviewed by me before merge.
- Never commit to main directly. Even on solo work — discipline.
```

Drop this in the repo root. Claude Code reads it at every session start.

---

## Daily Workflow Patterns

### Pattern 1 — Plan-then-execute (default)

For any non-trivial task, run in two phases:

```bash
# Plan mode (Opus, deep thinking)
claude
> /plan
> Implement the mastery decay engine per docs/02_TECHNICAL_ARCHITECTURE.md § Mastery Model.
> Read the existing event sourcing setup in apps/api/src/edututor_api/services/.
> Produce a plan: schema changes, new files, test coverage, migration steps.
> Do NOT write code yet.

# Review the plan, push back, refine.
# Then:
> Looks good. Execute the plan. Stop after migrations are written but before running them.
```

opusplan handles this automatically — Opus during planning, Sonnet during execution.

### Pattern 2 — Curriculum ingestion (high token cost, plan carefully)

Curriculum source documents (NZQA standards, CIE syllabi, exemplars) are dense PDFs. Burning Opus on raw extraction is wasteful.

```bash
# Pass 1: Haiku for structure extraction
claude --model haiku
> Read packs/source/cie_9702_physics.pdf.
> Extract every learning objective into structured YAML with the schema in
> packages/curriculum-packs/_schema/concept.yaml.
> Output to packs/draft/cie_9702_physics_concepts.yaml.
> Do not interpret or summarise. Verbatim extraction only.

# Pass 2: Opus for mapping decisions
claude --model opus
> Take packs/draft/cie_9702_physics_concepts.yaml.
> Cross-reference with packages/curriculum-packs/ncea_l1_physics_2024/concepts/.
> For each CIE concept, identify the NCEA equivalent (or "no equivalent").
> Mark cases where CIE goes deeper than NCEA — these are the M5→E7 lift opportunities.
```

### Pattern 3 — Rapid iteration on prompts (this matters a lot)

Tutoring quality is *prompt-dependent*. You will iterate on prompts dozens of times. Set up a tight loop:

```bash
# In one terminal:
claude
> Iterate on apps/api/src/edututor_api/llm/prompts/anchor_phase.txt.
> Run apps/api/scripts/eval_anchor.py against fixtures/anchor_test_cases.json
> after every change. Keep iterating until eval score >= 0.85.

# Eval script outputs JSON; Claude reads, adjusts prompt, re-runs.
```

The eval script is the limiter. Build it before you need it. See Phase 1 Week 4.

### Pattern 4 — Headless / scripted (Phase 7 schema track)

For the parallel NCEA schema versioning track, you'll occasionally want to scrape and reprocess policy documents. Use headless mode:

```bash
claude --print --output-format json \
  -p "Read scripts/data/ncea_consultation_outcome_2026.pdf. \
      Extract any decision affecting credential schemas. \
      Output strict JSON: {decisions: [{date, schema_affected, change, source_quote}]}." \
  > out/schema_changes_$(date +%Y%m%d).json
```

Cheap, repeatable, scriptable. Don't burn interactive Opus time on this.

---

## Subagents Worth Defining

Subagents isolate context — useful when you don't want exploration polluting the main session.

Place in `.claude/agents/`:

### `curriculum-validator.md`
```markdown
---
name: curriculum-validator
description: Validates extracted curriculum concepts against authoritative sources.
  Spawn when concepts have been extracted but not yet verified.
effort: high
---

You verify that curriculum concept files match their authoritative source.

Process:
1. Read the concept YAML file passed in the prompt.
2. Read the source document referenced in the file's `source` field.
3. For each concept, check that learning objectives, prerequisites, and standard
   references match the source document.
4. Output a strict JSON report: {validated: [...], discrepancies: [...]}.

Do NOT modify files. Read-only validation.
Do NOT make pedagogical judgements. Match source exactly.
```

### `mastery-engine-debugger.md`
```markdown
---
name: mastery-engine-debugger
description: Diagnoses unexpected mastery state transitions. Spawn when a concept
  unexpectedly moved into "Owned" or "At Risk" state.
effort: xhigh
---

You diagnose mastery state machine anomalies.

Process:
1. Given a student_id and concept_id, query the event store for all relevant events.
2. Replay the mastery state machine deterministically.
3. Identify the exact event that triggered the unexpected state.
4. Output: {final_state, trigger_event, reasoning_trace}.

Domain rules to enforce:
- Three-hurdle model: Solve 0.3 + Explain 0.4 + Transfer 0.3.
- Owned requires score >=0.85 AND >=5 attempts AND >=2 surfaces AND >=7 days AND retest passed.
- Decay is exponential, half-life 14 days (per-concept tunable).

Read-only. Do not write to event store.
```

Spawn with `Task tool` when needed. Subagent context is isolated; it returns a summary, not its full reasoning trace.

---

## MCP Servers Worth Adding

For this project specifically:

### `claude-context` (semantic codebase search)
Once the codebase exceeds ~50 files, semantic search reduces context bloat dramatically.

```bash
# Install per upstream instructions
# Then in CLAUDE.md, add:
# "Use claude-context search_codebase before refactoring shared services
#  (mastery_engine, session_orchestrator, llm/client.py)."
```

### Filesystem MCP (built-in)
Default. No setup needed.

### Postgres MCP (optional, Phase 4+)
Once schema stabilises, a Postgres MCP server lets Claude Code query the dev DB directly during debugging without you copy-pasting query results. Useful, but security-sensitive — read-only role only.

---

## Hooks for Safety

Hooks prevent Claude Code from doing dangerous things. Place in `.claude/hooks/`:

### Pre-commit guardrail
```yaml
# .claude/hooks/pre-write.yaml
trigger: before_write
pattern: "**/*.env*"
action: deny
message: "Refusing to write to .env files. Use .env.example for templates."
```

### Migration safety
```yaml
trigger: before_command
pattern: "alembic upgrade"
action: prompt
message: "About to run a migration. Confirm you have a backup."
```

### Forbidden import detection
```yaml
trigger: after_write
pattern: "**/*.py"
action: lint
command: "uv run python scripts/check_forbidden_imports.py {file}"
```

The forbidden imports check enforces the "no direct anthropic import in business logic" rule from `CLAUDE.md`.

---

## Context Window Management

Phase A codebase will reach 100–200 files by Week 13. Even with 1M context, naïve loading wastes tokens.

| Command | Use when |
|---|---|
| `/context` | Check current context usage |
| `/compact` | Summarise current session, drop intermediate exchanges. Use before long tasks. |
| `/clear` | Wipe session entirely. Use when switching between unrelated tasks. |
| `/resume` | Resume previous session. Use when re-entering a task across days. |

**Rule of thumb:** Run `/compact` every ~90 minutes of active work. Run `/clear` when switching from "build mastery engine" to "review parent dashboard wireframe".

---

## Cost Control Discipline

Set monthly budget cap up front. For this project:

- Phase 0–4 estimate: $80–$150/month at moderate use (Max plan covers most).
- Phase 5 estimate: $40–$80/month (less new work, more debugging).
- Phase 7 (parallel): $20/month (cheap headless scrapes).

If running on API rather than Max plan, set:
```bash
export ANTHROPIC_USAGE_LIMIT_USD=200    # hard cap per month
```

Watch for runaway loops. The single most expensive failure mode: Claude Code in agent mode generating tests, running them, fixing them, re-running, in a loop where the test never passes because the test itself is wrong. Always set max iterations on autonomous loops.

---

## What This Guide Will Not Tell You

- How to write good Socratic prompts. That's a craft, learned through iteration with Student A.
- Whether your concept graph is good. NZQA exemplars and your own reading of marking schedules are the truth source.
- When to override Claude Code's recommendations. Often. It optimises for code quality; you optimise for "moves Student A toward E7".

The tool is a multiplier. The judgement remains yours.

---

## Quickstart for Day 1

```bash
# Clone and bootstrap
git clone <your-repo-url> edututor && cd edututor
./scripts/bootstrap.sh

# Drop CLAUDE.md from this guide into the repo root
cp docs/05_CLAUDE_CODE_GUIDE.md.fixtures/CLAUDE.md .   # or write directly

# Launch Claude Code
claude --model opusplan
> /context                                # confirm CLAUDE.md loaded
> Read docs/03_BUILD_ROADMAP.md Phase 1 Week 1.
> Plan the curriculum ingestion pipeline. Do not write code yet.

# Review plan, push back, refine, then execute.
```

By Saturday morning of Week 1 you should have NCEA L1 Physics Wave standards parsed and stored. If not, the plan was wrong, not the tool.
