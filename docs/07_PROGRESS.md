# EduTutor AI — Build Progress

**Updated:** 2026-05-30
**Branch:** `claude/project-value-viability-UAqiP` ([PR #1](https://github.com/upon-hub/iknow/pull/1))
**Operating principle:** `demo-sell-build` — no demo, no sale; no sale, no point building.

---

## TL;DR

A **runnable MVP demo exists today** with **zero infrastructure** (no Docker /
Postgres / Redis / NATS) and **no API key required**. One command brings up a
two-panel web demo: a student runs a graded tutoring session; the parent dashboard
lights up live with a **multi-concept weekly rollup** as concepts move
Untouched → At Risk → Consolidating → Owned, plus a **Saturday digest** preview.

```bash
# one command (no Docker): http://localhost:8000
cd apps/api && uv sync --extra dev
uv run uvicorn edututor_api.main:app --reload --port 8000

# or fully containerised, any host:
docker compose up --build
```

Quality bar: **38 tests pass, ruff clean, mypy strict clean.** CI enforces this on
every push/PR. **Deploy-ready** for local Ubuntu / VPS / Azure — see
[`docs/08_DEPLOYMENT.md`](08_DEPLOYMENT.md). Verified live end-to-end.

---

## What's built (against the roadmap)

| Roadmap area | Status | Where |
|---|---|---|
| **Strategy / value position** | ✅ Done | `docs/06_VALUE_VIABILITY_ASSESSMENT.md` (incl. Koji/Brilliant competitor read) |
| **Marking pipeline** (existential risk first) | ✅ Mechanism done | `services/marking.py` — two-call extract→grade, exemplar-anchored |
| **Marking reliability harness** | ✅ Done (awaiting real data) | `services/marking_eval.py` — QWK + strict trust gate (exact≥85% AND κ≥0.80) |
| **Mastery engine** (3-hurdle, decay, Owned gate) | ✅ Done | `services/mastery_engine.py` — pure, deterministic, event-projected |
| **Event store** | ✅ Done (zero-infra) | `storage/event_store.py` — append-only JSONL; async, asyncpg-swappable |
| **Session orchestrator** (state machine) | ✅ Done | `services/session_orchestrator.py` — open→anchor→practice→transfer→close |
| **Curriculum pack loader** | ✅ Done | `curriculum/pack.py` + `packages/curriculum-packs/ncea_l1_physics_waves/` |
| **HTTP API + demo UI** | ✅ Done | `main.py` + `static/demo.html` — student + parent panels |
| **Offline demo grader** | ✅ Done | `llm/heuristic.py` — answer-responsive, no key needed |
| **Parent weekly rollup** (Phase 2) | ✅ Done | `services/rollup_engine.py` — multi-concept, clustered, trajectory, readiness %, intervention windows |
| **Saturday digest** | ✅ Done | `services/digest.py` (text+HTML) + `workers/digest_cron.py` (cron) |
| **CI** | ✅ Done | `.github/workflows/ci.yml` — ruff + mypy + pytest on every push/PR |
| **Deploy packaging** | ✅ Done | `Dockerfile` + `docker-compose.yml` + `docs/08_DEPLOYMENT.md` (local/VPS/Azure) |

### Invariants honoured from day one
- Mastery **score never shown to students**; parent view is categorical only.
- Mastery is a **projection recomputed on read**, never cached (no Redis needed to comply).
- Events are **append-only**.
- All LLM access behind `llm/client.py`; **no provider SDK in business logic**.
- Pydantic v2 domain models; async throughout; ruff + mypy-strict enforced.

---

## What's NOT done yet (honest)

| Gap | Why it matters | Next step |
|---|---|---|
| **Gold-set data is PLACEHOLDER** | Marking numbers validate the *mechanism only*, not real accuracy | Replace `rubric/exemplars/gold_set.yaml` with authoritative NZQA gradings, set `source: verified`, re-run `marking_eval`. **This is the real Phase-1 go/no-go gate.** |
| Sessions are in-memory | Restart loses the session cursor (events persist fine) | Fine for demo; persist session state at Phase B |
| Single concept cluster (Waves) | Demo scope; rollup already multi-concept within it | Add subjects/clusters per roadmap Phase 4 |
| No auth, no Next.js frontend | Out of Phase-A scope | Embedded HTML is the Phase-A surface; Next.js when productising |
| Digest email not actually sent | Renderer done (text+HTML); delivery is Phase B | Wire an SMTP/API sender; cron already generates the files |
| Event store is JSONL file | Right for 2 students / zero-infra | Async interface = drop-in asyncpg swap at Phase B |

---

## Deploy

One container, zero external infra. Full instructions (local Ubuntu / VPS / Azure,
systemd, cron) in [`docs/08_DEPLOYMENT.md`](08_DEPLOYMENT.md).

```bash
docker compose up --build          # http://localhost:8000
```

---

## Commit trail (this branch)

1. `docs:` value & viability assessment (continue/drop decision support)
2. `docs:` Koji (Brilliant) competitive reference point
3. `feat:` marking reliability spike (infra-independent)
4. `feat:` session loop + mastery engine (zero-infra, runnable)
5. `feat:` runnable MVP demo — web UI + FastAPI (zero-infra, no key)
6. `feat:` Phase 2 parent rollup + digest, CI, and deploy-ready packaging

---

## Recommended next move

The code path is proven and deploy-ready; **data is now the gate**. Two tracks:

1. **To sell:** deploy (`docker compose up`) and screen-record a strong session vs a
   weak one — parent panel lighting up, weekly rollup filling, Saturday digest preview.
   That recording IS the sales asset.
2. **To validate (real go/no-go):** drop in authoritative NZQA Waves marking schedule +
   ~30 verified gold answers, run `marking_eval`. PASS = green light; FAIL = the cheapest
   kill-signal available.

### What I need from you to go further (in priority order)
1. **An `ANTHROPIC_API_KEY`** (or confirm the env var is set on your deploy host) — to
   flip grading from offline heuristic to live Claude.
2. **Authoritative NZQA Waves data** — the marking schedule + grade-band exemplars +
   ~30 real graded answers. This is what turns the demo into a validated product.
3. **Where you want it deployed** (local Ubuntu box / a VPS IP / Azure) — I'll tailor
   the exact deploy steps and, if a VPS, the HTTPS reverse-proxy config.
