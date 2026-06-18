# iKnow — AI Edu Tutor — API (Phase A, zero-infra runnable slice)

A complete, runnable Phase-1 vertical slice with **no infrastructure** — no Docker,
Postgres, Redis, or NATS. A full tutoring session runs end-to-end and produces a
mastery projection, persisting events to a plain append-only file.

Built in two parts, risk-first:

1. **Marking spike** — the existential risk (see `docs/06_VALUE_VIABILITY_ASSESSMENT.md`
   §4). If the system can't grade like NZQA, nothing on top of it is trustworthy.
2. **Session loop + mastery engine** — the daily product: state machine grades each
   answer, appends an event, and re-projects mastery on read.

## Run the demo (the thing you show and sell with)

One command, no Docker, no DB, no API key — a clickable two-panel demo:

```bash
cd apps/api
uv sync --extra dev
uv run uvicorn edututor_api.main:app --reload --port 8000
# open http://localhost:8000
```

Left: a student runs a Wave Behaviour session (Solve → Explain → Transfer), graded
live. Right: the **parent dashboard** lights up as the concept moves
Untouched → At Risk → Consolidating → Owned. Grading is answer-responsive even
offline (good answers earn M/E, wrong physics earns N), so the demo feels real with
zero secrets. Set `ANTHROPIC_API_KEY` to switch grading to live Claude — the UI shows
a badge for which mode is active.

`demo-sell-build`: this is the sellable artifact. The parent panel is the value
proposition — the accountability layer a raw chatbot can't give you.

## Run a session in the terminal (no UI)

```bash
# full session, offline, no API key, no infra:
uv run python -m edututor_api.run_session --demo

# real session against Claude:
ANTHROPIC_API_KEY=... uv run python -m edututor_api.run_session
```

## How it fits together (all behind the `llm/client.py` boundary)

```
run_session ─▶ Session (state machine: open→anchor→practice→transfer→close)
                 ├─ mark_answer ──▶ extract evidence (Haiku) → assign band (Sonnet)
                 ├─ JsonlEventStore.append  (append-only events.jsonl)
                 └─ project_concept ◀─ read all events → three-hurdle score + Owned gate
```

Mastery is **always recomputed from the event store on read** — never cached — so the
"projection, not source-of-truth" invariant holds with zero infra. Swapping the file
store for asyncpg later is a drop-in: the interface is already async.

---

## The marking reliability harness

If the system can't grade an answer the way NZQA would, nothing built on top of it
is trustworthy — so this is validated independently, **infra-independent**: just
curriculum data → LLM → grade → measured against a human-graded gold set.

## What it does

1. Loads a curriculum pack (`packages/curriculum-packs/<pack_id>/`).
2. For each gold-set answer, runs the two-call marking pipeline:
   - **extract** rubric evidence (Haiku) — what does the answer actually show?
   - **assign** a grade band (Sonnet), anchored on worked exemplars.
3. Compares predictions to the human gradings and reports reliability:
   exact agreement, adjacent agreement, **quadratic weighted kappa**, a confusion
   matrix, per-band recall, and a strict **trust gate** (exact ≥ 85% AND κ ≥ 0.80).

## Run it

```bash
cd apps/api
uv sync --extra dev

# offline — verifies the mechanism + metrics, no API key needed
uv run pytest

# real eval against Claude — needs a key
cp .env.example .env && $EDITOR .env     # set ANTHROPIC_API_KEY
uv run python -m edututor_api.services.marking_eval ncea_l1_physics_waves
```

## IMPORTANT: the gold set is PLACEHOLDER

The bundled `ncea_l1_physics_waves` pack uses **invented** answers and **guessed**
gradings so the pipeline runs end-to-end today. Every run prints a warning while
this is true. To get a real go/no-go signal:

1. Replace `rubric.yaml` / `exemplars.yaml` with the **authoritative NZQA**
   marking schedule and exemplars.
2. Replace `gold_set.yaml` with **real answers graded against that schedule**
   (≥ ~30 items, balanced across bands, including A/M and M/E borderlines —
   that's where LLM markers fail). Set `source: verified` on each.
3. Re-run. Spawn the `curriculum-validator` subagent to check the pack against
   the source documents.

A genuine PASS on a *verified* gold set is the Phase-1 exit signal. A FAIL is the
cheapest kill-signal you'll ever get.
