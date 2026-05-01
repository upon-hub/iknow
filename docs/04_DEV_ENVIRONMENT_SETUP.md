# EduTutor AI — Dev Environment Setup

**Audience:** Solo developer (you), executing Phase A on local machine + Azure AU-East.
**Stack:** Python 3.12 + FastAPI backend, Next.js 15 frontend, Postgres 16 + pgvector, Redis 7, NATS, Langfuse self-hosted (or Cloud for Phase A).
**Deployment target:** Azure Container Apps in AU-East (Sydney) for NZ data residency.

---

## Prerequisites

| Tool | Version | Install method (macOS) | Notes |
|---|---|---|---|
| Python | 3.12+ | `brew install python@3.12` | uv handles this too |
| uv | latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | Replaces pip, poetry, venv |
| Node.js | 22 LTS | `brew install node@22` | Voice edge later; frontend now |
| pnpm | 9+ | `npm i -g pnpm` | Workspace management |
| Docker Desktop | latest | `brew install --cask docker` | Local stack |
| PostgreSQL client | 16 | `brew install postgresql@16` | psql for ad hoc work |
| Azure CLI | latest | `brew install azure-cli` | Deployment |
| Claude Code | latest | See `05_CLAUDE_CODE_GUIDE.md` | Primary build tool |
| Git | 2.40+ | `brew install git` | |
| GitHub CLI | latest | `brew install gh` | PR workflow |
| direnv | latest | `brew install direnv` | Per-directory env vars |

---

## Repo Structure

Monorepo. pnpm workspaces for JS, uv workspace for Python. Single git repo, deployable services live as separate Container Apps.

```
edututor/
├── .github/
│   └── workflows/
│       ├── ci.yml                   # lint, typecheck, test on PR
│       └── deploy.yml               # build + push to ACR, deploy on main
├── apps/
│   ├── api/                         # FastAPI backend
│   │   ├── pyproject.toml
│   │   ├── src/
│   │   │   └── edututor_api/
│   │   │       ├── __init__.py
│   │   │       ├── main.py
│   │   │       ├── config.py
│   │   │       ├── routes/
│   │   │       ├── services/
│   │   │       │   ├── session_orchestrator.py
│   │   │       │   ├── mastery_engine.py
│   │   │       │   ├── marking_pipeline.py
│   │   │       │   ├── credential_schema.py
│   │   │       │   └── pathway_engine.py
│   │   │       ├── models/
│   │   │       │   ├── domain/
│   │   │       │   └── db/
│   │   │       ├── llm/
│   │   │       │   ├── client.py
│   │   │       │   ├── routing.py
│   │   │       │   └── prompts/
│   │   │       └── workers/
│   │   │           ├── recompute_cron.py
│   │   │           └── event_handlers.py
│   │   └── tests/
│   ├── web/                         # Next.js frontend
│   │   ├── package.json
│   │   ├── next.config.ts
│   │   ├── src/
│   │   │   ├── app/
│   │   │   │   ├── student/         # student-facing chat surface
│   │   │   │   └── parent/          # parent dashboard
│   │   │   ├── components/
│   │   │   └── lib/
│   │   └── tests/
│   └── voice-edge/                  # Node 22, deferred to Phase B
│       └── package.json
├── packages/
│   ├── shared-types/                # TS types shared between web and API
│   └── curriculum-packs/            # NCEA, CIE, IB packs as data
│       ├── ncea_l1_physics_2024/
│       ├── ncea_l1_math_2024/
│       ├── cie_9702_physics/
│       └── cie_9709_math/
├── infra/
│   ├── docker-compose.yml           # local stack
│   ├── docker-compose.dev.yml       # overrides for dev
│   ├── azure/
│   │   ├── bicep/                   # IaC for Azure resources
│   │   └── deploy.sh
│   └── migrations/                  # Alembic migrations
├── docs/
│   ├── 00_PROJECT_OVERVIEW.md
│   ├── 01_PRODUCT_STRATEGY.md
│   ├── 02_TECHNICAL_ARCHITECTURE.md
│   ├── 03_BUILD_ROADMAP.md
│   ├── 04_DEV_ENVIRONMENT_SETUP.md
│   ├── 05_CLAUDE_CODE_GUIDE.md
│   └── adr/                         # Architecture Decision Records
├── scripts/
│   ├── bootstrap.sh                 # one-shot env setup
│   ├── seed_curriculum.py           # ingest curriculum packs to DB
│   └── reset_local_db.sh
├── CLAUDE.md                        # Claude Code project context
├── .env.example
├── .gitignore
├── pyproject.toml                   # uv workspace root
├── pnpm-workspace.yaml              # pnpm workspace root
├── package.json
└── README.md
```

---

## Local Stack — Docker Compose

`infra/docker-compose.yml`:

```yaml
version: "3.9"

services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_DB: edututor
      POSTGRES_USER: edututor
      POSTGRES_PASSWORD: localdev_only
    ports:
      - "5432:5432"
    volumes:
      - pg_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U edututor"]
      interval: 5s
      timeout: 3s
      retries: 5

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5

  nats:
    image: nats:2.10-alpine
    command: ["-js", "-m", "8222"]
    ports:
      - "4222:4222"
      - "8222:8222"
    healthcheck:
      test: ["CMD", "wget", "-qO-", "http://localhost:8222/healthz"]
      interval: 5s
      timeout: 3s
      retries: 5

  langfuse-db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: langfuse
      POSTGRES_USER: langfuse
      POSTGRES_PASSWORD: localdev_only
    volumes:
      - langfuse_pg:/var/lib/postgresql/data

  langfuse:
    image: langfuse/langfuse:latest
    depends_on:
      - langfuse-db
    environment:
      DATABASE_URL: postgresql://langfuse:localdev_only@langfuse-db:5432/langfuse
      NEXTAUTH_SECRET: change_me_local_only
      SALT: change_me_local_only
      NEXTAUTH_URL: http://localhost:3001
    ports:
      - "3001:3000"

volumes:
  pg_data:
  redis_data:
  langfuse_pg:
```

**Run:**
```bash
cd infra
docker compose up -d
docker compose ps    # verify all healthy
```

For Phase A, **Langfuse Cloud free tier is acceptable** if local self-hosted is fragile. Set `LANGFUSE_HOST=https://cloud.langfuse.com` in `.env` and skip the langfuse services in compose.

---

## Backend — Python + FastAPI

### Initial setup

```bash
cd apps/api
uv init --package edututor_api
uv add fastapi uvicorn pydantic pydantic-settings sqlmodel asyncpg redis nats-py
uv add ollama anthropic openai google-generativeai   # LLM clients (Ollama primary; others optional fallback)
uv add langfuse opentelemetry-api opentelemetry-sdk opentelemetry-instrumentation-fastapi
uv add --dev pytest pytest-asyncio httpx ruff mypy alembic
```

### `pyproject.toml` (relevant sections)

```toml
[project]
name = "edututor-api"
version = "0.1.0"
requires-python = ">=3.12"

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "B", "UP", "SIM"]

[tool.mypy]
python_version = "3.12"
strict = true
plugins = ["pydantic.mypy"]
```

### Run dev server

```bash
cd apps/api
uv run uvicorn edututor_api.main:app --reload --port 8000
```

### Database migrations

```bash
cd apps/api
uv run alembic init -t async ../../infra/migrations
# After model changes:
uv run alembic revision --autogenerate -m "describe change"
uv run alembic upgrade head
```

### Apply pgvector extension on first run

```sql
-- Run once after Postgres comes up
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;     -- for fuzzy concept matching
```

---

## Frontend — Next.js 15 + Tailwind 4

### Initial setup

```bash
cd apps/web
pnpm create next-app@latest . --typescript --tailwind --app --src-dir --turbopack
pnpm add @tanstack/react-query zustand
pnpm add -D @types/node
```

### Install shadcn/ui

```bash
cd apps/web
pnpm dlx shadcn@latest init
pnpm dlx shadcn@latest add button card dialog input form
```

### Run dev server

```bash
cd apps/web
pnpm dev    # localhost:3000
```

### Connection to API

`apps/web/src/lib/api.ts`:

```typescript
const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    throw new Error(`API ${res.status}: ${await res.text()}`);
  }
  return res.json() as Promise<T>;
}
```

---

## Environment Variables

`.env.example` (committed):

```bash
# === LLM ===
# Primary: Ollama Cloud Pro (USD $20/mo flat, multi-agent routing)
OLLAMA_API_KEY=
OLLAMA_HOST=https://ollama.com

# Optional fallback chain (resilience only, not used by default)
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
GEMINI_API_KEY=

# === Database ===
DATABASE_URL=postgresql+asyncpg://edututor:localdev_only@localhost:5432/edututor
REDIS_URL=redis://localhost:6379/0
NATS_URL=nats://localhost:4222

# === Observability ===
LANGFUSE_HOST=http://localhost:3001
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317

# === App ===
ENVIRONMENT=local
LOG_LEVEL=DEBUG
SESSION_COST_BUDGET_NZD=0.40

# === Phase A specifics ===
STUDENT_A_ID=
STUDENT_B_ID=
PARENT_USER_ID=
```

`.env` (gitignored, local secrets) is created from `.env.example` per machine. Use `direnv` to auto-load on `cd`.

For production: secrets stored in Azure Key Vault, injected at Container Apps startup.

---

## Curriculum Pack Format

Curriculum packs are data, not code. Stored as versioned directories under `packages/curriculum-packs/`. Each pack contains:

```
ncea_l1_physics_2024/
├── pack.yaml                    # metadata, schema version, valid year range
├── concepts/
│   ├── waves/
│   │   ├── wave_basics.yaml
│   │   ├── reflection.yaml
│   │   └── interference.yaml
│   ├── mechanics/
│   └── ...
├── standards/
│   ├── as90938.yaml             # NCEA achievement standard
│   └── as90940.yaml
├── exemplars/                   # NZQA Excellence-level sample answers
│   └── waves_e8_2024.md
└── papers/                      # past papers (PDF + extracted text)
    └── 2024_external.pdf
```

`pack.yaml`:

```yaml
pack_id: ncea_l1_physics_2024
schema_version: 1
credential_schema: ncea_v2024
valid_from: 2024-01-01
valid_to: 2027-12-31
subject: physics
level: 1
source: NZQA
license: crown_copyright_educational_use
last_updated: 2026-04-29
```

Concept file:

```yaml
concept_id: wave_reflection
cluster: waves
prerequisites: [wave_basics]
ncea_standards: [as90938]
cie_equivalents: [9702_chapter_15_section_3]
evidence_rules:
  solve:
    weight: 0.3
    examples_pool: papers/2022,2023,2024
  explain:
    weight: 0.4
    rubric: exemplars/waves_e8_2024.md
  transfer:
    weight: 0.3
    examples_pool: cie_9702_unfamiliar_contexts
mastery_decay_half_life_days: 14
```

---

## Azure Deployment (Phase A — Light, Phase B — Hardened)

### Phase A approach
- Single Resource Group `rg-edututor-au-east`.
- Container Apps for API and worker processes.
- Azure Database for PostgreSQL Flexible Server (Burstable B1ms — small, cheap).
- Azure Cache for Redis (Basic C0).
- Azure Container Registry (Basic).
- Static Web Apps for frontend.
- Cost target: under NZD $80/month at 2-student usage.

### Bicep skeleton

`infra/azure/bicep/main.bicep`:

```bicep
param location string = 'australiaeast'
param environment string = 'phase-a'
param projectName string = 'edututor'

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: '${projectName}-law-${environment}'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

// ... ACR, Container Apps Environment, Postgres, Redis, etc.
```

Deployment is **out of scope until Week 14**. Local development is sufficient through Phase 4. Don't burn time on Azure setup before the engine works locally.

---

## One-Shot Bootstrap

`scripts/bootstrap.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

# Verify prerequisites
for cmd in docker pnpm uv node python3.12; do
  command -v "$cmd" >/dev/null 2>&1 || {
    echo "ERROR: $cmd not found. See docs/04_DEV_ENVIRONMENT_SETUP.md"
    exit 1
  }
done

# Copy env if not present
[ -f .env ] || cp .env.example .env

# Install JS deps
pnpm install

# Install Python deps
uv sync

# Bring up local stack
cd infra && docker compose up -d && cd ..

# Wait for Postgres
until docker compose -f infra/docker-compose.yml exec -T postgres pg_isready -U edututor >/dev/null 2>&1; do
  echo "Waiting for postgres..."
  sleep 2
done

# Apply pgvector + run migrations
docker compose -f infra/docker-compose.yml exec -T postgres psql -U edututor -d edututor \
  -c "CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS pg_trgm;"

cd apps/api && uv run alembic upgrade head && cd ../..

echo "Bootstrap complete. Next: edit .env with API keys, then run:"
echo "  pnpm --filter web dev    # frontend on 3000"
echo "  uv run --directory apps/api uvicorn edututor_api.main:app --reload --port 8000"
```

`chmod +x scripts/bootstrap.sh` once committed.

---

## Run Commands Cheat Sheet

```bash
# Bring up local stack
cd infra && docker compose up -d

# Backend
cd apps/api && uv run uvicorn edututor_api.main:app --reload --port 8000

# Frontend
cd apps/web && pnpm dev

# Run migrations after model change
cd apps/api && uv run alembic revision --autogenerate -m "msg" && uv run alembic upgrade head

# Lint + typecheck
cd apps/api && uv run ruff check . && uv run mypy .
cd apps/web && pnpm lint && pnpm typecheck

# Tests
cd apps/api && uv run pytest
cd apps/web && pnpm test

# Reset local DB (destructive)
./scripts/reset_local_db.sh

# Tear down stack
cd infra && docker compose down

# Tear down stack + delete data
cd infra && docker compose down -v
```

---

## Secret Management Pattern

| Environment | Secret store | Loader |
|---|---|---|
| Local dev | `.env` (gitignored) | direnv → process env |
| CI | GitHub Actions secrets | injected at job start |
| Azure prod | Azure Key Vault | Container Apps secret references |

**Never commit** `.env`, `*.pem`, API keys, ATAR table source URLs with auth tokens, or student PII. Pre-commit hook with `gitleaks` recommended.

---

## What's Deliberately Not Set Up Yet

| Item | Why | When |
|---|---|---|
| Azure deployment | Local dev sufficient through Week 13 | Week 14 |
| Voice edge (Node 22) | Phase A is text-only | Phase B |
| Multi-tenant auth | Single household | Phase B |
| Stripe / billing | Personal use | Phase B |
| Production OTEL → Grafana Cloud | Local Grafana fine for 2 students | Week 14 |
| CDN / image optimisation | Frontend is internal-only | Phase B |
