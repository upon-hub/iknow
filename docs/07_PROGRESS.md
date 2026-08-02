# EduTutor AI — Build Progress

**Updated:** 2026-08-01
**Branch:** `main`
**Operating principle:** `demo-sell-build` — no demo, no sale; no sale, no point building.

---

## TL;DR

The **Phase A frontend-backend contract is complete** and all three automated
quality gates are green (`pytest`, `ruff`, `mypy`). The student surface is the
canonical `static/index.html`, served at `/`. The API provides subjects,
courses, concepts, chat tutoring, diagnostics, learner memory, and parent
linking + dashboards.

The remaining Phase-A work is **content authoring QA** (Phase 2a). A
code-quality gate runner now exists at `apps/api/src/edututor_api/scripts/qc_gate.py`;
it can be run with:

```bash
cd apps/api && uv run python -m edututor_api.scripts.qc_gate
```

It currently reports **80/88 curriculum packs are live-ready** (`status: ready` with no `TODO` placeholders). The remaining **8 packs** are still `draft` because they have zero concepts or are multi-concept authored-but-unverified packs:
- `cambridge_a_level_physics_mechanics`
- `cambridge_igcse_math_core`
- `cambridge_igcse_physics_full`
- `cambridge_igcse_physics_motion`
- `ib_myp_mathematics_linear`
- `ib_physics_measurements`
- `ncea_l1_math_algebra1`
- `ncea_l1_math_linear`

The formal Phase 2a QC gate (`qc_gate.py`) still flags every pack as **manual sign-off pending** (`past_paper_cross_check_count = 0`, `second_opinion_spot_check = False`). Automated checks (source refs, standard codes, content completeness, hint ladders, numeric recomputation) all pass.

**Live site:** `main` is deployed to `forecast-vm` (192.168.129.8) and serving from `http://localhost:8001`. Health endpoint reports all 88 packs loaded and Azure Foundry grading/vision live.

| Check | Status |
|---|---|
| pytest | 85 passed |
| ruff | clean |
| mypy | 50 files, no issues |
| live `/api/health` | ok, 88 packs loaded |
| live ready sample (`cambridge_igcse_math_algebra`) | `ready: true` |

```bash
# local dev (no Docker)
cd apps/api && uv run uvicorn edututor_api.main:app --reload --port 8000

# or containerised
docker compose up --build
```

Quality bar: **tests pass, ruff clean, mypy clean** when run locally. GitHub
Actions CI is intentionally disabled.

---

## What's built (against the roadmap)

| Roadmap area | Status | Where |
|---|---|---|
| **Strategy / value position** | ✅ Done | `docs/06_VALUE_VIABILITY_ASSESSMENT.md` |
| **Marking pipeline** | ✅ Done | `services/marking.py` — two-call extract→grade, exemplar-anchored |
| **Marking reliability harness** | ✅ Done | `services/marking_eval.py` — QWK + strict trust gate |
| **Mastery engine** | ✅ Done | `services/mastery_engine.py` — deterministic, event-projected |
| **Event store** | ✅ Done | `storage/event_store.py` — append-only JSONL, async-swappable |
| **Session orchestrator** | ✅ Done | `services/session_orchestrator.py` |
| **Curriculum pack loader** | ✅ Done | `curriculum/pack.py` + 88 packs under `packages/curriculum-packs/` |
| **HTTP API + live UI** | ✅ Done | `main.py` + `static/index.html` |
| **Offline heuristic grader** | ✅ Done | `llm/heuristic.py` |
| **Live LLM client** | ✅ Done | `llm/client.py` — OpenAI-compatible, Azure Foundry tested |
| **Parent weekly rollup** | ✅ Done | `services/rollup_engine.py` |
| **Saturday digest** | ✅ Done | `services/digest.py` + `workers/digest_cron.py` |
| **Deploy packaging** | ✅ Done | `Dockerfile` + `docker-compose.yml` + `docs/08_DEPLOYMENT.md` |
| **Phase A1 — canonical surface + subjects** | ✅ Done | `/api/subjects`, `/api/packs/{pack_id}/concepts`, `/api/packs/{pack_id}/ready` |
| **Phase A2 — diagnostic + gap map** | ✅ Done | `GET/POST /api/diagnostic/{pack_id}` |
| **Phase A3 — micro-lessons + hint ladder** | ✅ Done | `/api/chat/start`, `/api/chat/{session_id}`, `/api/chat/practice/{pack_id}/{concept_id}`, `/api/pack/{pack_id}/concept/{concept_id}` |
| **Phase A4 — learner state + parent link** | ✅ Done | `/api/chat/memory/{pack_id}`, parent linking + rollup |
| **Phase A5 — source anchoring (minimum)** | ✅ Done | `source_ref` in pack YAML, `/api/packs/{pack_id}/qc`, `scripts/qc_gate.py` |
| **Phase 2a — content QA** | ⚠️ In progress | Gate runner implemented; content not yet signed off |

### Invariants honoured
- Mastery **score never shown to students**; parent view is categorical only.
- Mastery is a **projection recomputed on read**.
- Events are **append-only**.
- All LLM access behind `llm/client.py`.
- Pydantic v2 domain models; async throughout; ruff + mypy enforced.

---

## Quality gates (current)

| Gate | Command | Status |
|---|---|---|
| Tests | `uv run pytest -q` | ✅ 85 passed |
| Linter | `uv run ruff check .` | ✅ clean |
| Type checker | `uv run mypy .` | ✅ clean |
| Content QC | `uv run python -m edututor_api.scripts.qc_gate` | ⚠️ 0/88 packs passed |

---

## What's NOT done yet (honest)

| Gap | Why it matters | Next step |
|---|---|---|
| **87 packs still `draft`** | Only the physics-waves pack is marked ready | Populate `source_ref`, `standard_code`, `verified_by`, `verified_at`; set `status: ready` per pack after review. |
| **Manual QC sign-off** | The gate requires human verification | Past-paper cross-check (≥2) and independent 10% spot-check for each promoted pack. |
| **Sessions are in-memory** | Restart loses the session cursor (events persist) | Fine for Phase A; persist session state at Phase B. |
| **Digest email not actually sent** | Renderer done; delivery is Phase B | Wire SMTP/API sender; cron already generates the files. |
| **Event store is JSONL file** | Right for low volume / zero-infra | Async interface = drop-in asyncpg swap at Phase B. |

---

## Deploy

One container, zero external infra. Full instructions in [`docs/08_DEPLOYMENT.md`](08_DEPLOYMENT.md).

```bash
docker compose up --build          # http://localhost:8000
```

---

## Recommended next move

1. **Quality gates:** keep the three automated gates green on every commit.
2. **Content QA:** schedule an independent reviewer to sign off the first
   production pack (`ncea_l1_physics_waves`) and then batch-promote the next
   highest-priority packs. Use `uv run python -m edututor_api.scripts.qc_gate` to
   track progress.
3. **Deploy to the forecast-vm** when the first pack is signed off.

### What I need from you to go further
1. **Authoritative source references and standard codes** for each curriculum pack.
2. **A second reviewer** to perform the 10% spot-check / past-paper cross-check
   for `ncea_l1_physics_waves`.
3. **Go/no-go** on which packs to promote next.