# EduTutor API — Phase 1 marking spike

The **first thing built**, because marking reliability is the existential risk
(see `docs/06_VALUE_VIABILITY_ASSESSMENT.md` §4). If the system can't grade an
answer the way NZQA would, nothing built on top of it is trustworthy — and we
want to discover that in days, not weeks.

This spike is **infra-independent**: no Postgres / Redis / NATS. Just curriculum
data → LLM → grade → measured against a human-graded gold set.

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
