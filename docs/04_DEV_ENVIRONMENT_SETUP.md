# EduTutor AI — Dev Environment Setup

**Audience:** Solo developer.
**Last verified:** 2026-05-31.

> **Read this first.** Phase A is deliberately **zero-infrastructure**: one Python
> service (`apps/api`), an append-only JSONL event store, and an embedded HTML demo
> page. There is **no** Postgres / Redis / NATS / Langfuse stack, no Next.js
> frontend, no Alembic migrations, and no `bootstrap.sh` yet — those belong to the
> **Phase-B target** described at the end. If a command or path isn't in the
> "Current setup" section below, it doesn't exist yet. See `docs/07_PROGRESS.md`.

---

## Prerequisites (current)

| Tool | Version | Install | Notes |
|---|---|---|---|
| Python | 3.12+ | `uv python install 3.12` | uv manages it |
| uv | latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | replaces pip/venv |
| Docker | latest | distro package or Docker Desktop | only for containerised run/deploy |
| Git | 2.40+ | distro package | |

That's all you need to run, test, and demo. No database client, no Node, no cloud
account.

---

## Actual repo structure (current)

```
iknow/
├── apps/
│   └── api/                          # the entire backend + demo UI
│       ├── pyproject.toml            # deps, managed by uv
│       ├── uv.lock
│       ├── Dockerfile                # build context = repo root
│       ├── README.md
│       ├── src/edututor_api/
│       │   ├── main.py               # FastAPI app + serves the demo UI
│       │   ├── run_session.py        # CLI: run a full session offline
│       │   ├── config.py
│       │   ├── api/                  # questions, demo sample answers
│       │   ├── llm/
│       │   │   ├── client.py         # ONLY provider-SDK boundary; Protocol + stub
│       │   │   ├── heuristic.py      # offline answer-responsive grader (no key)
│       │   │   └── provider.py       # picks live-Claude vs offline
│       │   ├── models/domain/        # Pydantic v2 domain models
│       │   ├── services/
│       │   │   ├── marking.py        # two-call extract -> grade pipeline
│       │   │   ├── marking_eval.py   # reliability harness (QWK + trust gate)
│       │   │   ├── mastery_engine.py # event projection, 3-hurdle, Owned gate
│       │   │   ├── rollup_engine.py  # weekly parent rollup
│       │   │   ├── session_orchestrator.py  # open->...->close state machine
│       │   │   └── digest.py         # Saturday digest renderer (text + HTML)
│       │   ├── storage/event_store.py # append-only JSONL store (async)
│       │   ├── workers/digest_cron.py # Saturday 06:00 NZT digest worker
│       │   └── static/index.html      # the two-panel live UI
│       │   └── static/parent-dashboard.html  # parent view
│       └── tests/                    # pytest, co-located by area
├── packages/curriculum-packs/
│   └── ncea_l1_physics_waves/        # pack.yaml, rubric, exemplars, gold_set (PLACEHOLDER)
├── scripts/
│   ├── deploy_ubuntu.sh              # local Ubuntu / Hyper-V VM
│   ├── deploy_droplet.sh             # DigitalOcean Sydney
│   └── deploy_azure.sh               # Azure Container Apps (productisation)
├── docker-compose.yml                # one service, named volume, zero external infra
├── docs/                             # 00,03,04,05,06,07,08,09 (01,02 never written)
├── CLAUDE.md
└── README.md
```

Runtime data (`apps/api/data/events.jsonl`, `data/digests/`) is gitignored and created
on first run.

---

## Setup & run (current)

```bash
# one-time
cd apps/api
uv sync --extra dev

# run the app (API + embedded demo UI) -> http://localhost:8000
uv run uvicorn edututor_api.main:app --reload --port 8000
```

Open `http://localhost:8000`: the embedded page runs the learner-first practice flow and exposes parent proof as a secondary layer. Grading uses the configured backend provider; set provider keys in the deployment environment.

### Other entry points

```bash
# a full session in the terminal, offline
uv run python -m edututor_api.run_session --demo

# generate the weekly digest from stored events
uv run python -m edututor_api.workers.digest_cron --stdout

# marking reliability eval (needs real NZQA data + a key — see docs/09)
ANTHROPIC_API_KEY=... uv run python -m edututor_api.services.marking_eval ncea_l1_physics_waves
```

### Local quality gate (run before every commit)

```bash
cd apps/api
uv run ruff check .
uv run mypy .
uv run pytest
```

GitHub Actions CI is intentionally disabled for this repo; run these locally before committing.

---

## Containerised run

```bash
# from repo root
docker compose up --build            # -> http://localhost:8000
ANTHROPIC_API_KEY=sk-ant-... docker compose up --build   # live grading
```

The named volume `edututor_data` persists the event store across restarts.

---

## Environment variables (current)

Only one matters today. Copy `apps/api/.env.example` to `apps/api/.env`:

```bash
ANTHROPIC_API_KEY=           # optional; offline heuristic grading if empty
# MODEL_EXTRACT / MODEL_GRADE / TEMPERATURE / MAX_TOKENS have sensible defaults
```

Never commit `.env` (it's gitignored).

---

## Deployment

See `docs/08_DEPLOYMENT.md` — local Ubuntu / Hyper-V, DigitalOcean Sydney (recommended
cloud), and Azure Container Apps, all scripted in `scripts/`.

---

## Curriculum pack format

A pack is data, not code, under `packages/curriculum-packs/<pack_id>/`. The marking
spike needs four files:

```
ncea_l1_physics_waves/
├── pack.yaml         # metadata + holistic band descriptors (N/A/M/E) + cluster
├── rubric.yaml       # markable criteria, with Achieved/Merit/Excellence per criterion
├── exemplars.yaml    # calibration answers at known bands
└── gold_set.yaml     # human-graded answers for the reliability eval
```

The bundled pack is **PLACEHOLDER** data (flagged at runtime). Replacing it with
authoritative NZQA content is the real validation step — see `docs/09_NZQA_DATA_KIT.md`.

---

## Phase-B target stack (NOT built — the locked vision)

When Phase A validates and productisation begins, the architecture grows into the
stack named in `docs/00_PROJECT_OVERVIEW.md`. None of this exists yet; do not assume
it when working in the codebase:

- **Data:** PostgreSQL 16 + pgvector replaces the JSONL store (the event-store
  interface is already async, so it's a drop-in swap), Redis 7 for cached projections.
- **Messaging:** NATS/JetStream for event fan-out.
- **Frontend:** Next.js 15 (App Router) + Tailwind + shadcn/ui, replacing the embedded
  HTML page. Would live in `apps/web/` with a pnpm workspace.
- **Migrations:** Alembic, reversible, down-migrations tested in CI.
- **Observability:** OpenTelemetry → Grafana, Langfuse tracing on every LLM call.
- **Cloud:** Azure Container Apps in `australiaeast` (Sydney) for NZ data residency.
- **LLM:** multi-provider routing with OpenAI / Gemini fallback.

Each of these is real work deferred until the Phase-B gate passes (`docs/03_BUILD_ROADMAP.md`).
