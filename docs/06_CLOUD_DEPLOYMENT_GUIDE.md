# EduTutor AI — Cloud Deployment Guide

**Audience:** Solo developer (Lawrence), deploying Phase A from Windows machine.
**Last verified:** 2026-04-30.
**When to execute:** Phase 5 Week 14 per `03_BUILD_ROADMAP.md`. Local Docker Compose (`04_DEV_ENVIRONMENT_SETUP.md`) is sufficient until then.

> For platform/SaaS decisions on **other** projects, see `07_PLATFORM_SAAS_REFERENCE.md`. This document covers only EduTutor-AI Phase A/B deployment.

---

## 0. Before You Start — Decision Checklist

Read this section. Pick a path. Then read only that path's section in detail.

| Criterion | Path A (Fly.io + Supabase) | Path B (Azure Container Apps) |
|---|---|---|
| Phase A monthly cost (NZD) | $44–56 | $68–90 |
| Data residency (student PII) | Fly syd + Supabase ap-southeast-2 + Upstash syd | australiaeast (Sydney) |
| NZ Privacy Act 2020 compliance docs | Good (AWS DPA via Supabase, Cloudflare DPA via Vercel) | Excellent (Azure DPA, SOC 2, ISO 27001) |
| Phase B enterprise / school sales story | Weaker — migration likely at productisation | Native — DPA templates, SLAs |
| Time to first deploy (evenings) | ~3–4 hrs | ~5–7 hrs |
| IaC maturity | fly.toml + CLI | Bicep |
| Scales to 50 students | Yes, with care | Yes, cleanly |

**Default recommendation:** Path A for Phase A (personal use). If you know you're heading to Phase B with school customers within 6 months, start on Path B to avoid migration.

LLM provider on either path: **Ollama Cloud Pro** (USD $20/mo flat, multi-agent routing). See Section 3.

---

## 1. Platform Decision Matrix

Full evaluation, including disqualified options:

| Platform | Phase A NZD/mo | Sydney region | pgvector | Verdict |
|---|---|---|---|---|
| **Fly.io + Supabase + Upstash + Vercel** | $44–56 | ✓ all | ✓ Supabase | **Path A — recommended** |
| **Azure Container Apps + Postgres Flex + Redis-as-CA** | $68–90 | ✓ australiaeast | ✓ extension | **Path B — Phase B-ready** |
| Fly.io + Neon + Upstash + Vercel | $44–56 | ✓ Neon (aws-ap-southeast-2) | ✓ | Valid alternative to Path A; Neon's scale-to-zero is the trade-off vs. Supabase's bundled features |
| GCP Cloud Run + Cloud SQL + Memorystore | $50–60 | ✓ australia-southeast1 | ✓ | Memorystore Redis Basic minimum is expensive |
| AWS ECS Fargate + RDS + ElastiCache | $60–80+ | ✓ ap-southeast-2 | ✓ | NAT gateway + ALB push above budget |
| DigitalOcean App Platform (syd1) | $27–45 | ✓ syd1 | ✓ | Cheapest, but thinner compliance docs for Phase B |
| Railway | N/A | ✗ | N/A | **Disqualified** — no AU region |
| Render | N/A | ✗ | N/A | **Disqualified** — no AU region |

LLM platforms separately evaluated:

| LLM Provider | NZD/mo (typical Phase A) | Verdict |
|---|---|---|
| **Ollama Cloud Pro** | $33 (flat) | **Default — multi-agent routing, sovereign-friendly** |
| Anthropic Claude (Sonnet primary) | $40–100 (variable) | Optional fallback for resilience |
| OpenRouter | $40–120 + 5.5% markup | Alternative if Ollama doesn't have a needed model |
| OpenAI / Gemini direct | $30–80 (variable) | Tertiary fallback |

---

## 2. Architecture Overview

### Path A — Fly.io + Supabase + Ollama Cloud

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       EduTutor AI — PATH A (Fly.io)                         │
│              Data residency: Australia / Sydney + Ollama Cloud              │
└─────────────────────────────────────────────────────────────────────────────┘

┌──────────────┐    HTTPS    ┌─────────────────────────────────────────────┐
│  Student /   │────────────▶│        Vercel Edge Network (CDN)            │
│  Parent      │             │   Next.js 15 SSR (App Router)               │
│  Browser     │◀────────────│   Static assets + SSR pages                 │
└──────────────┘             └────────────────┬────────────────────────────┘
                                              │ HTTPS
                                              ▼
                             ┌─────────────────────────────────────────────┐
                             │     Fly.io — syd region                     │
                             │  ┌───────────────────────────────────────┐  │
                             │  │  edututor-api (FastAPI)               │  │
                             │  │  Session orchestrator                 │  │
                             │  │  llm/client.py → Ollama Cloud         │  │
                             │  │  OTel + Langfuse tracing              │  │
                             │  └─────────┬───────────────┬─────────────┘  │
                             │            │               │                │
                             │  ┌─────────▼──┐  ┌────────▼──────────────┐  │
                             │  │ edututor-  │  │  nats-server          │  │
                             │  │ worker     │  │  JetStream            │  │
                             │  │ (cron)     │  │  internal only        │  │
                             │  └────────────┘  └───────────────────────┘  │
                             └─────────────────────────────────────────────┘
                  │                   │                   │
                  ▼                   ▼                   ▼
       ┌─────────────────┐  ┌──────────────────┐  ┌──────────────────────┐
       │ Supabase        │  │ Upstash Redis    │  │ Ollama Cloud (Pro)   │
       │ ap-southeast-2  │  │ Sydney region    │  │ Multi-model API      │
       │ Postgres 16     │  │ Mastery cache    │  │ gpt-oss / llama3.3 / │
       │ + pgvector      │  │ Event projection │  │ qwen3 / deepseek-r1  │
       └─────────────────┘  └──────────────────┘  └──────────────────────┘

       (Optional fallback: Anthropic / OpenAI / Gemini if Ollama down)
```

### Path B — Azure Container Apps + Ollama Cloud

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                EduTutor AI — PATH B (Azure Container Apps)                  │
│            Resource Group: rg-edututor-au-east / australiaeast              │
└─────────────────────────────────────────────────────────────────────────────┘

┌──────────────┐    HTTPS    ┌─────────────────────────────────────────────┐
│  Student /   │────────────▶│   Azure Static Web Apps                     │
│  Parent      │             │   Next.js 15 (Hybrid SSR) + global CDN      │
│  Browser     │◀────────────│                                             │
└──────────────┘             └────────────────┬────────────────────────────┘
                                              │ HTTPS
                                              ▼
                             ┌─────────────────────────────────────────────┐
                             │  Azure Container Apps Environment           │
                             │  (australiaeast / Sydney)                   │
                             │  ┌──────────────────────────────────────┐   │
                             │  │  edututor-api  external ingress      │   │
                             │  └──────┬─────────────┬─────────────────┘   │
                             │         │             │                     │
                             │  ┌──────▼──────┐  ┌──▼──────────────────┐  │
                             │  │ worker      │  │  nats-server        │  │
                             │  │ Container   │  │  JetStream internal │  │
                             │  │ Apps Job    │  └─────────────────────┘  │
                             │  │ (Sat cron)  │  ┌─────────────────────┐  │
                             │  └─────────────┘  │  redis:7-alpine CA  │  │
                             │                   │  internal           │  │
                             │                   └─────────────────────┘  │
                             └─────────────────────────────────────────────┘
                       │                          │
                       ▼                          ▼
           ┌────────────────────┐    ┌────────────────────────────┐
           │ Azure DB for       │    │ Ollama Cloud (Pro)         │
           │ Postgres Flex      │    │ Multi-model API            │
           │ B1ms + pgvector    │    │ gpt-oss / llama3.3 /       │
           │ australiaeast      │    │ qwen3 / deepseek-r1        │
           └────────────────────┘    └────────────────────────────┘
                       │
                       ▼
           ┌────────────────────┐    ┌────────────────────────────┐
           │ Azure Key Vault    │    │ Azure Container Registry   │
           │ All secrets        │    │ Basic                      │
           │ Managed identity   │    │                            │
           └────────────────────┘    └────────────────────────────┘
```

---

## 3. LLM Strategy — Ollama Cloud Pro Multi-Agent Routing

### 3.1 Why Ollama Cloud Pro

**Decision:** Ollama Cloud Pro is the primary LLM provider for both Path A and Path B.

**Rationale:**
- **Flat USD $20/month** vs. variable $40–100 with Anthropic at Phase A token volumes. Predictable cost.
- **Multi-model in one API token** — Llama 3.x, Qwen 2.5/3, gpt-oss, deepseek-r1, glm-4. Different models for different roles without juggling vendor accounts.
- **3 concurrent sessions** on Pro tier. Enough for Phase A (2 students × 1 session + 1 spare for marking/system tasks). Becomes a hard ceiling at Phase B — see §3.3.
- **Open-weight models** mean no vendor model deprecation surprises mid-school-year.

### 3.2 Multi-agent role map

The `apps/api/src/edututor_api/llm/routing.py` module routes by **task type**, not by model name. Model assignments live in config and swap without code changes.

| Role | Phase A Ollama model | Why |
|---|---|---|
| Student-facing tutoring turn | `gpt-oss:120b` or `llama3.3:70b` | High instruction-following; large enough for E-level Socratic dialogue |
| Classification / intent / routing | `qwen3:4b` or `llama3.1:8b` | Fast, cheap, deterministic on structured tasks |
| Marking / rubric extraction | `qwen3:14b` or `deepseek-r1:14b` | Reliable structured output; reasoning model for E-level grade calls |
| Hard-case reasoning (transfer, edge marking) | `deepseek-r1:70b` or `gpt-oss:120b` | Reasoning-tuned, justifies grade band assignments |
| Curriculum graph extraction (offline batch) | `qwen3:14b` | Verbatim extraction at low cost |

Config lives in `apps/api/config/llm_routing.yaml`:

```yaml
provider: ollama_cloud
base_url: https://ollama.com
roles:
  tutor: gpt-oss:120b
  classifier: qwen3:4b
  marker: qwen3:14b
  hard_case: deepseek-r1:70b
  ingestion_batch: qwen3:14b
fallback_chain:
  - anthropic            # only if ollama unreachable
  - openai
```

### 3.3 Concurrent-session ceiling

Ollama Pro = 3 concurrent inference streams. Beyond that, requests queue.

**Phase A capacity check:** 2 students × at-most-1 active session = 2 streams. Mastery recompute cron (Saturday 06:00 NZT) and curriculum ingestion are batchable and don't compete. **Headroom = 1.**

**Upgrade triggers — flag when any of these hit:**
- Concurrent active students ≥ 3 (Phase B 5+ student cohort).
- Real-time marking + tutoring colliding (e.g., student A is in session while system is marking student B's submitted essay).
- Voice surface added (long-running streams, holds a session slot).

**Mitigations before paying for higher Ollama tier:**
1. Queue non-realtime calls (marking, ingestion) and serialise them.
2. Route the lowest-priority role (classifier) to a cheap pay-per-token alternative (Groq free tier or OpenRouter).
3. Then upgrade Ollama Cloud tier or activate Anthropic for overflow.

### 3.4 Optional Anthropic fallback chain

Anthropic stays in the codebase as **resilience only**, not primary. Trigger fallback when:
- Ollama Cloud returns 5xx for >30s.
- Latency on tutoring role exceeds 15s p95 sustained.
- Specific model unavailable (e.g. `gpt-oss:120b` cold-loading).

`llm/client.py` wrapper handles the fallback transparently. No prompt rewrites needed — Anthropic Claude models accept similar instruction patterns.

### 3.5 Data residency for student content sent to Ollama Cloud

Ollama Cloud routes inference through partner GPU clouds. Region varies by model. Treat Ollama Cloud as an **external processor outside Sydney**.

**Mitigation rules — encoded in `llm/client.py`:**
- Strip student names, emails, DOB from any prompt before sending.
- Replace with stable opaque IDs (`student_a`, `student_b`).
- Pedagogical content (responses, attempts, mastery deltas) can flow.
- Parent identity never sent to LLM at all.

This is consistent with NZ Privacy Act 2020 IPP 11 (cross-border disclosure) since pseudonymised pedagogical content is not personal information per se. Document this rationale in `02_TECHNICAL_ARCHITECTURE.md` § Privacy when that file is authored.

---

## 4. Cost Breakdown by Path

### Path A — Fly.io + Supabase + Upstash + Vercel + Ollama Cloud

| Service | Tier | USD/mo | NZD/mo |
|---|---|---|---|
| Fly.io edututor-api | shared-cpu-1x, 256MB, syd | $3–5 | $5–8 |
| Fly.io edututor-worker | shared-cpu-1x, 256MB, syd | $2–3 | $3–5 |
| Fly.io edututor-nats | shared-cpu-1x, 256MB, syd | $2–3 | $3–5 |
| Supabase | Free (500MB DB, 50K MAU) | $0 | $0 |
| Upstash Redis | PAYG (~10K commands/day at Phase A) | $0–3 | $0–5 |
| Vercel | Hobby (free) | $0 | $0 |
| Langfuse | Cloud free tier | $0 | $0 |
| **Ollama Cloud Pro** | $20 flat | $20 | $33 |
| **Path A total** | | **$27–34** | **$44–56** |

### Path B — Azure Container Apps + Ollama Cloud

| Service | SKU | USD/mo | NZD/mo |
|---|---|---|---|
| Azure Container Apps — API | 0.5 vCPU, 1GB, min 0 | $5–8 | $8–13 |
| Azure Container Apps — Worker | 0.25 vCPU, 0.5GB | $2–4 | $3–6 |
| Azure Container Apps — NATS | 0.25 vCPU, 0.5GB | $2–4 | $3–6 |
| Azure Container Apps — Redis (alpine) | 0.25 vCPU, 0.5GB | $2–4 | $3–6 |
| Azure DB for Postgres Flex | B1ms (1 vCore, 2GB), 32GB | $15–18 | $24–29 |
| Azure Container Registry | Basic | $5 | $8 |
| Azure Static Web Apps | Free | $0 | $0 |
| Azure Key Vault | Standard, ~1K ops/day | $0.50 | $0.80 |
| Log Analytics | ~1GB/day ingest | $2–4 | $3–6 |
| Langfuse | Cloud free tier | $0 | $0 |
| **Ollama Cloud Pro** | $20 flat | $20 | $33 |
| **Path B total** | | **$53–67** | **$86–108** |

**Path B cost optimisation — swap Postgres Flex for Supabase Free:** drops Postgres line to $0, lands Path B total at NZD $62–79. Trade-off: Postgres lives outside the Azure resource group (Supabase runs on AWS ap-southeast-2). Acceptable for Phase A; revisit at Phase B if compliance auditor wants single-cloud.

---

## 5. PATH A — Fly.io + Supabase + Upstash + Vercel + Ollama Cloud

### 5.1 Prerequisites & CLI Setup (Windows)

```powershell
# Fly CLI
winget install superfly.flyctl
fly version
fly auth login

# Vercel CLI
npm install -g vercel
vercel login

# Supabase CLI
npm install -g supabase
supabase login

# Already installed per 04_DEV_ENVIRONMENT_SETUP.md:
# - GitHub CLI (gh)
# - Docker Desktop
# - Node.js 22, pnpm
# - Python 3.12, uv
```

WSL or Git Bash works for `bash` / `openssl` commands later in this guide.

### 5.2 Supabase Setup (Sydney / ap-southeast-2)

```powershell
# Create project via Supabase dashboard:
# https://supabase.com/dashboard → New project
#   Name: edututor-phase-a
#   Region: Southeast Asia (Sydney) → ap-southeast-2
#   Plan: Free tier
#   DB password: generate with `openssl rand -base64 24` and store in 1Password
```

Enable extensions and set up schemas:

```sql
-- Run in Supabase SQL editor (Dashboard → SQL Editor)
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Separate schema for Langfuse (if self-hosting Langfuse later)
CREATE SCHEMA IF NOT EXISTS langfuse;
```

Get the connection string:

```
Dashboard → Project Settings → Database → Connection string
Use the "Transaction" pooler URL for asyncpg:
postgresql+asyncpg://postgres.<project-ref>:<password>@aws-0-ap-southeast-2.pooler.supabase.com:6543/postgres
```

Run Alembic migrations:

```powershell
cd apps\api
$env:DATABASE_URL = "postgresql+asyncpg://postgres.xxx:pass@aws-0-ap-southeast-2.pooler.supabase.com:6543/postgres"
uv run alembic upgrade head
```

**Free tier caveat:** project pauses after 7 days inactivity. Daily use prevents this. If you take a break (school holidays), `supabase projects list` then reactivate via dashboard before resuming.

### 5.3 Upstash Redis Setup

Console: https://console.upstash.com → Create Database

```
Name: edututor-redis
Region: ap-southeast-2 (Sydney)
Type: Regional (not Global — saves cost at Phase A)
TLS: Enabled
Eviction: allkeys-lru (mastery cache is rebuildable from event store)
```

Copy the `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN`. For asyncio Redis client, use the standard Redis URL:

```
rediss://default:<token>@ap-southeast-2-1.upstash.io:6379
```

Set a daily command limit in Upstash console → Settings → Daily Command Limit → 500,000. This prevents runaway loops from causing bill spikes.

### 5.4 Fly.io API Service

`infra/fly/api/fly.toml`:

```toml
app = "edututor-api"
primary_region = "syd"

[build]
  dockerfile = "../../../apps/api/Dockerfile"
  build_target = "production"

[env]
  ENVIRONMENT = "production"
  LOG_LEVEL = "INFO"
  PORT = "8000"

[[services]]
  protocol = "tcp"
  internal_port = 8000
  auto_stop_machines = true
  auto_start_machines = true
  min_machines_running = 0

  [[services.ports]]
    port = 443
    handlers = ["tls", "http"]

  [[services.ports]]
    port = 80
    handlers = ["http"]
    [services.ports.force_https]
      enabled = true

  [services.http_checks]
    interval = 30000
    timeout = 5000
    grace_period = "10s"
    method = "get"
    path = "/health"

[[vm]]
  size = "shared-cpu-1x"
  memory = "256mb"
```

Deploy:

```bash
# From repo root
fly launch --no-deploy --config infra/fly/api/fly.toml
fly deploy --config infra/fly/api/fly.toml
fly status --config infra/fly/api/fly.toml
```

### 5.5 Fly.io Worker Service

`infra/fly/worker/fly.toml`:

```toml
app = "edututor-worker"
primary_region = "syd"

[build]
  dockerfile = "../../../apps/api/Dockerfile"
  build_target = "worker"

[env]
  ENVIRONMENT = "production"
  LOG_LEVEL = "INFO"

[processes]
  worker = "uv run python -m edututor_api.workers.recompute_cron"

[[vm]]
  size = "shared-cpu-1x"
  memory = "256mb"

[machines]
  auto_destroy = false
```

Worker uses internal Python scheduler (e.g., `apscheduler`) to fire the Saturday 06:00 NZT mastery recompute. No external cron needed.

### 5.6 NATS on Fly

`infra/fly/nats/fly.toml`:

```toml
app = "edututor-nats"
primary_region = "syd"

[build]
  image = "nats:2.10-alpine"

[processes]
  nats = "nats-server -js -m 8222"

[[services]]
  protocol = "tcp"
  internal_port = 4222
  # No external ports — internal Fly network only

[[vm]]
  size = "shared-cpu-1x"
  memory = "256mb"
```

API and worker reach NATS via Fly's internal DNS: `nats://edututor-nats.internal:4222`.

### 5.7 Langfuse — Cloud Free Tier (Recommended)

```
1. Sign up at https://cloud.langfuse.com
2. Create project: edututor-phase-a
3. Project Settings → API keys → create new
4. Copy LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY
5. LANGFUSE_HOST=https://cloud.langfuse.com
```

Self-hosted Langfuse on Fly is documented as Path A.alt below, only if Cloud free tier limits become a problem (50K events/month — Phase A consumes < 5K).

### 5.8 Vercel — Next.js Frontend

```powershell
cd apps\web
vercel link
# Choose: Link to existing project or create new
# Project name: edututor-web

# Environment variables
vercel env add NEXT_PUBLIC_API_BASE production
# Value: https://edututor-api.fly.dev

# Deploy preview
vercel
# Deploy production
vercel --prod
```

Vercel auto-detects Next.js. No `vercel.json` needed unless adding redirects.

### 5.9 Ollama Cloud Pro — API Token Setup

```
1. Sign up at https://ollama.com → Settings → Subscription → Pro ($20/mo)
2. Settings → API Keys → Create new key
3. Copy the key — store as OLLAMA_API_KEY
```

Test the API:

```bash
curl https://ollama.com/api/chat \
  -H "Authorization: Bearer $OLLAMA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen3:4b",
    "messages": [{"role": "user", "content": "Say ok"}],
    "stream": false
  }'
```

Python client (`apps/api/src/edututor_api/llm/client.py`) — minimal sketch:

```python
from ollama import AsyncClient

class LLMClient:
    def __init__(self, api_key: str):
        self.client = AsyncClient(
            host="https://ollama.com",
            headers={"Authorization": f"Bearer {api_key}"},
        )

    async def chat(self, role: str, messages: list[dict]) -> str:
        model = self._role_to_model(role)  # reads config/llm_routing.yaml
        response = await self.client.chat(model=model, messages=messages)
        return response["message"]["content"]
```

The roles → model mapping per Section 3.2 lives in YAML config so it swaps without code changes.

### 5.10 Secrets — Fly + Vercel + GitHub Actions

```bash
# All API secrets in one batch
fly secrets set --config infra/fly/api/fly.toml \
  DATABASE_URL="postgresql+asyncpg://postgres.xxx:pass@aws-0-ap-southeast-2.pooler.supabase.com:6543/postgres" \
  REDIS_URL="rediss://default:token@ap-southeast-2-1.upstash.io:6379" \
  NATS_URL="nats://edututor-nats.internal:4222" \
  OLLAMA_API_KEY="ollama-pro-..." \
  OLLAMA_HOST="https://ollama.com" \
  ANTHROPIC_API_KEY="sk-ant-api03-..." \
  LANGFUSE_HOST="https://cloud.langfuse.com" \
  LANGFUSE_PUBLIC_KEY="pk-lf-..." \
  LANGFUSE_SECRET_KEY="sk-lf-..." \
  SESSION_COST_BUDGET_NZD="0.40" \
  STUDENT_A_ID="..." \
  STUDENT_B_ID="..." \
  PARENT_USER_ID="..."

# Verify (values masked)
fly secrets list --config infra/fly/api/fly.toml

# Worker shares the same DB/Redis/Ollama secrets — repeat for worker config:
fly secrets set --config infra/fly/worker/fly.toml ...
```

### 5.11 GitHub Actions CI/CD — Path A

`.github/workflows/deploy-fly.yml`:

```yaml
name: Deploy to Fly.io (Path A)

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

env:
  FLY_API_TOKEN: ${{ secrets.FLY_API_TOKEN }}

jobs:
  ci:
    name: Lint, typecheck, test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - uses: astral-sh/setup-uv@v3

      - name: Backend CI
        working-directory: apps/api
        env:
          DATABASE_URL: ${{ secrets.TEST_DATABASE_URL }}
          REDIS_URL: ${{ secrets.TEST_REDIS_URL }}
          OLLAMA_API_KEY: ${{ secrets.OLLAMA_API_KEY }}
        run: |
          uv sync
          uv run ruff check .
          uv run mypy .
          uv run pytest --tb=short -q

      - uses: actions/setup-node@v4
        with: { node-version: "22" }
      - uses: pnpm/action-setup@v4
        with: { version: 9 }

      - name: Frontend CI
        working-directory: apps/web
        run: |
          pnpm install --frozen-lockfile
          pnpm lint
          pnpm typecheck

  deploy-api:
    needs: ci
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: superfly/flyctl-actions/setup-flyctl@master
      - run: fly deploy --config infra/fly/api/fly.toml --remote-only
      - run: fly deploy --config infra/fly/worker/fly.toml --remote-only

  deploy-web:
    needs: ci
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
        with: { version: 9 }
      - run: pnpm add -g vercel
      - working-directory: apps/web
        env:
          VERCEL_TOKEN: ${{ secrets.VERCEL_TOKEN }}
        run: vercel --prod --token=$VERCEL_TOKEN
```

GitHub Actions secrets required:
- `FLY_API_TOKEN` — `fly auth token`
- `VERCEL_TOKEN` — Vercel dashboard
- `TEST_DATABASE_URL` — Supabase connection (separate test schema or branch)
- `TEST_REDIS_URL` — Upstash test database
- `OLLAMA_API_KEY` — for CI integration tests

### 5.12 Path A Smoke Tests

```bash
# 1. API health
curl https://edututor-api.fly.dev/health
# Expected: {"status":"ok","db":"connected","redis":"connected","nats":"connected"}

# 2. pgvector extension
curl https://edututor-api.fly.dev/health/db-extensions
# Expected: {"vector":true,"pg_trgm":true}

# 3. Ollama routing
curl -X POST https://edututor-api.fly.dev/debug/llm-ping \
  -H "Content-Type: application/json" \
  -d '{"role":"classifier","message":"hello"}'
# Expected: {"provider":"ollama_cloud","model":"qwen3:4b","response":"..."}

# 4. NATS JetStream
curl https://edututor-api.fly.dev/health/nats
# Expected: {"connected":true,"streams":["mastery-events"]}

# 5. Frontend loads
curl -I https://edututor-web.vercel.app
# Expected: HTTP 200

# 6. End-to-end: open frontend, start a session, observe Langfuse trace appearing
```

### 5.13 Path A Cost Summary

Recap from Section 4: **NZD $44–56/month** at 2-student Phase A usage. Single largest line is Ollama Cloud Pro ($33). Everything else combined is $11–23.

---

## 6. PATH B — Azure Container Apps + Ollama Cloud

### 6.1 Azure CLI + Bicep Prerequisites

```powershell
winget install Microsoft.AzureCLI
az login
az account set --subscription "<your-subscription-id>"
az bicep install
az extension add --name containerapp --upgrade
az provider register --namespace Microsoft.App
az provider register --namespace Microsoft.OperationalInsights
```

### 6.2 Resource Group

```bash
RESOURCE_GROUP="rg-edututor-au-east"
LOCATION="australiaeast"

az group create \
  --name $RESOURCE_GROUP \
  --location $LOCATION \
  --tags project=edututor phase=a owner=lawrence
```

### 6.3 Bicep Provisioning

`infra/azure/bicep/main.bicep` — single file, full provisioning:

```bicep
param location string = 'australiaeast'
param environment string = 'phase-a'
param projectName string = 'edututor'
param postgresAdminUser string = 'edututor_admin'
@secure()
param postgresAdminPassword string

var suffix = uniqueString(resourceGroup().id)

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: '${projectName}-law-${environment}'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: '${projectName}acr${suffix}'
  location: location
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
}

resource postgres 'Microsoft.DBforPostgreSQL/flexibleServers@2023-06-01-preview' = {
  name: '${projectName}-pg-${environment}'
  location: location
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    administratorLogin: postgresAdminUser
    administratorLoginPassword: postgresAdminPassword
    version: '16'
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
  }
}

resource pgFirewallRule 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2023-06-01-preview' = {
  parent: postgres
  name: 'AllowAzureServices'
  properties: { startIpAddress: '0.0.0.0', endIpAddress: '0.0.0.0' }
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: '${projectName}-kv-${suffix}'
  location: location
  properties: {
    sku: { family: 'A', name: 'standard' }
    tenantId: subscription().tenantId
    accessPolicies: []
    enableRbacAuthorization: true
    softDeleteRetentionInDays: 7
  }
}

resource caEnvironment 'Microsoft.App/managedEnvironments@2023-11-02-preview' = {
  name: '${projectName}-cae-${environment}'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalytics.properties.customerId
        sharedKey: logAnalytics.listKeys().primarySharedKey
      }
    }
  }
}

output acrLoginServer string = acr.properties.loginServer
output acrName string = acr.name
output postgresHost string = postgres.properties.fullyQualifiedDomainName
output caEnvironmentId string = caEnvironment.id
output keyVaultUri string = keyVault.properties.vaultUri
output keyVaultName string = keyVault.name
```

Deploy:

```bash
PG_PASS=$(openssl rand -base64 24)

az deployment group create \
  --resource-group rg-edututor-au-east \
  --template-file infra/azure/bicep/main.bicep \
  --parameters postgresAdminPassword="$PG_PASS" \
  --output json | tee infra/azure/deploy-outputs.json

# Save PG_PASS to Key Vault immediately
KV_NAME=$(jq -r '.properties.outputs.keyVaultName.value' infra/azure/deploy-outputs.json)
az keyvault secret set --vault-name $KV_NAME --name "PostgresAdminPassword" --value "$PG_PASS"
```

### 6.4 Postgres + pgvector Setup

```bash
PG_HOST=$(jq -r '.properties.outputs.postgresHost.value' infra/azure/deploy-outputs.json)

psql "host=$PG_HOST user=edututor_admin dbname=postgres sslmode=require" <<-SQL
  CREATE DATABASE edututor;
  \c edututor
  CREATE EXTENSION IF NOT EXISTS vector;
  CREATE EXTENSION IF NOT EXISTS pg_trgm;
SQL

# Run migrations
DATABASE_URL="postgresql+asyncpg://edututor_admin:$PG_PASS@$PG_HOST/edututor?ssl=true" \
  uv run --directory apps/api alembic upgrade head
```

**Cost-saving alternative:** skip Azure Postgres, point at the same Supabase Free instance from Path A (Section 5.2). Eliminates the $24-29/mo Postgres line. Trade-off: data leaves the Azure resource group boundary.

### 6.5 Redis as Container App (Phase A cost optimization)

Azure Cache for Redis Basic C0 is $13–16 USD/mo minimum. Run `redis:7-alpine` as a Container App for $2–4 USD instead. Acceptable for Phase A — mastery cache rebuilds from event store on container restart.

```bash
CAE_ID=$(jq -r '.properties.outputs.caEnvironmentId.value' infra/azure/deploy-outputs.json)

az containerapp create \
  --name edututor-redis \
  --resource-group rg-edututor-au-east \
  --environment $CAE_ID \
  --image redis:7-alpine \
  --command "redis-server" \
  --args "--maxmemory,200mb,--maxmemory-policy,allkeys-lru" \
  --cpu 0.25 --memory 0.5Gi \
  --min-replicas 1 --max-replicas 1 \
  --ingress internal --target-port 6379

# Internal URL: redis://edututor-redis:6379 (Container Apps internal DNS)
```

For Phase B, swap in managed Cache for Redis:

```bash
az redis create \
  --name edututor-redis-prod \
  --resource-group rg-edututor-au-east \
  --location australiaeast \
  --sku Basic --vm-size c0 \
  --enable-non-ssl-port false
```

### 6.6 Container Registry — Build & Push

```bash
ACR_NAME=$(jq -r '.properties.outputs.acrName.value' infra/azure/deploy-outputs.json)
ACR_SERVER=$(jq -r '.properties.outputs.acrLoginServer.value' infra/azure/deploy-outputs.json)

az acr login --name $ACR_NAME

az acr build \
  --registry $ACR_NAME \
  --image edututor-api:latest \
  --file apps/api/Dockerfile \
  --target production \
  .

az acr build \
  --registry $ACR_NAME \
  --image edututor-worker:latest \
  --file apps/api/Dockerfile \
  --target worker \
  .
```

**Cost-saving alternative:** use GitHub Container Registry (`ghcr.io`) instead of ACR. Saves ~USD $5/mo. Container Apps can pull from `ghcr.io` with a PAT.

### 6.7 Container Apps — API + Worker

```bash
KV_URI=$(jq -r '.properties.outputs.keyVaultUri.value' infra/azure/deploy-outputs.json)

# Store all secrets in Key Vault first
az keyvault secret set --vault-name $KV_NAME --name "DatabaseUrl" \
  --value "postgresql+asyncpg://edututor_admin:$PG_PASS@$PG_HOST/edututor?ssl=true"
az keyvault secret set --vault-name $KV_NAME --name "RedisUrl" \
  --value "redis://edututor-redis:6379"
az keyvault secret set --vault-name $KV_NAME --name "NatsUrl" \
  --value "nats://edututor-nats:4222"
az keyvault secret set --vault-name $KV_NAME --name "OllamaApiKey" --value "ollama-pro-..."
az keyvault secret set --vault-name $KV_NAME --name "OllamaHost" --value "https://ollama.com"
az keyvault secret set --vault-name $KV_NAME --name "AnthropicApiKey" --value "sk-ant-..."
az keyvault secret set --vault-name $KV_NAME --name "LangfusePublicKey" --value "pk-lf-..."
az keyvault secret set --vault-name $KV_NAME --name "LangfuseSecretKey" --value "sk-lf-..."

# Create API Container App with system-assigned identity
az containerapp create \
  --name edututor-api \
  --resource-group rg-edututor-au-east \
  --environment $CAE_ID \
  --image "$ACR_SERVER/edututor-api:latest" \
  --registry-server $ACR_SERVER \
  --registry-identity system \
  --cpu 0.5 --memory 1.0Gi \
  --min-replicas 0 --max-replicas 3 \
  --ingress external --target-port 8000 \
  --secrets \
    "database-url=keyvaultref:$KV_URI/secrets/DatabaseUrl,identityref:system" \
    "redis-url=keyvaultref:$KV_URI/secrets/RedisUrl,identityref:system" \
    "nats-url=keyvaultref:$KV_URI/secrets/NatsUrl,identityref:system" \
    "ollama-key=keyvaultref:$KV_URI/secrets/OllamaApiKey,identityref:system" \
    "anthropic-key=keyvaultref:$KV_URI/secrets/AnthropicApiKey,identityref:system" \
    "langfuse-pk=keyvaultref:$KV_URI/secrets/LangfusePublicKey,identityref:system" \
    "langfuse-sk=keyvaultref:$KV_URI/secrets/LangfuseSecretKey,identityref:system" \
  --env-vars \
    "DATABASE_URL=secretref:database-url" \
    "REDIS_URL=secretref:redis-url" \
    "NATS_URL=secretref:nats-url" \
    "OLLAMA_API_KEY=secretref:ollama-key" \
    "OLLAMA_HOST=https://ollama.com" \
    "ANTHROPIC_API_KEY=secretref:anthropic-key" \
    "LANGFUSE_HOST=https://cloud.langfuse.com" \
    "LANGFUSE_PUBLIC_KEY=secretref:langfuse-pk" \
    "LANGFUSE_SECRET_KEY=secretref:langfuse-sk" \
    "ENVIRONMENT=production" \
    "LOG_LEVEL=INFO"

# Grant identity Key Vault access
IDENTITY=$(az containerapp identity show -n edututor-api -g rg-edututor-au-east --query principalId -o tsv)
az role assignment create \
  --role "Key Vault Secrets User" \
  --assignee $IDENTITY \
  --scope $(az keyvault show -n $KV_NAME --query id -o tsv)
```

### 6.8 NATS as Container App

```bash
az containerapp create \
  --name edututor-nats \
  --resource-group rg-edututor-au-east \
  --environment $CAE_ID \
  --image nats:2.10-alpine \
  --command "nats-server" \
  --args "-js,-m,8222" \
  --cpu 0.25 --memory 0.5Gi \
  --min-replicas 1 --max-replicas 1 \
  --ingress internal --target-port 4222
```

### 6.9 Saturday Cron — Container Apps Job

For Path B, use Container Apps Job (cleaner than always-running worker for a weekly cron):

```bash
az containerapp job create \
  --name edututor-recompute-weekly \
  --resource-group rg-edututor-au-east \
  --environment $CAE_ID \
  --image "$ACR_SERVER/edututor-worker:latest" \
  --registry-server $ACR_SERVER \
  --registry-identity system \
  --trigger-type Schedule \
  --cron-expression "0 18 * * 5" \
  --replica-timeout 1800 \
  --cpu 0.25 --memory 0.5Gi \
  --secrets <same as API> \
  --env-vars <same as API>
# 0 18 * * 5 UTC = Saturday 06:00 NZT (DST: Saturday 07:00 NZT — adjust accordingly)
```

### 6.10 Static Web Apps — Next.js

```bash
az staticwebapp create \
  --name edututor-web \
  --resource-group rg-edututor-au-east \
  --source "https://github.com/upon-hub/iknow" \
  --location eastasia \
  --branch main \
  --app-location "apps/web" \
  --output-location ".next" \
  --login-with-github

az staticwebapp appsettings set \
  --name edututor-web \
  --resource-group rg-edututor-au-east \
  --setting-names \
    "NEXT_PUBLIC_API_BASE=https://edututor-api.<env-domain>"
```

### 6.11 GitHub Actions CI/CD — Path B (OIDC)

One-time OIDC federated identity setup:

```bash
# Create app + service principal
APP_ID=$(az ad app create --display-name edututor-github-actions --query appId -o tsv)
az ad sp create --id $APP_ID

# Grant Contributor on the resource group
SP_ID=$(az ad sp show --id $APP_ID --query id -o tsv)
SUB_ID=$(az account show --query id -o tsv)
az role assignment create \
  --role Contributor \
  --assignee $SP_ID \
  --scope /subscriptions/$SUB_ID/resourceGroups/rg-edututor-au-east

# Create federated credential for main branch
cat > /tmp/fed.json <<EOF
{
  "name": "github-main",
  "issuer": "https://token.actions.githubusercontent.com",
  "subject": "repo:upon-hub/iknow:ref:refs/heads/main",
  "audiences": ["api://AzureADTokenExchange"]
}
EOF

az ad app federated-credential create --id $APP_ID --parameters /tmp/fed.json

echo "AZURE_CLIENT_ID=$APP_ID"
echo "AZURE_TENANT_ID=$(az account show --query tenantId -o tsv)"
echo "AZURE_SUBSCRIPTION_ID=$SUB_ID"
```

`.github/workflows/deploy-azure.yml`:

```yaml
name: Deploy to Azure (Path B)

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

permissions:
  id-token: write
  contents: read

jobs:
  ci:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - uses: astral-sh/setup-uv@v3
      - working-directory: apps/api
        env:
          DATABASE_URL: ${{ secrets.TEST_DATABASE_URL }}
          REDIS_URL: ${{ secrets.TEST_REDIS_URL }}
          OLLAMA_API_KEY: ${{ secrets.OLLAMA_API_KEY }}
        run: |
          uv sync
          uv run ruff check .
          uv run mypy .
          uv run pytest --tb=short -q

  deploy:
    needs: ci
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    environment: production
    steps:
      - uses: actions/checkout@v4
      - uses: azure/login@v2
        with:
          client-id: ${{ secrets.AZURE_CLIENT_ID }}
          tenant-id: ${{ secrets.AZURE_TENANT_ID }}
          subscription-id: ${{ secrets.AZURE_SUBSCRIPTION_ID }}

      - name: Build & Push API
        run: |
          az acr build --registry ${{ secrets.ACR_NAME }} \
            --image edututor-api:${{ github.sha }} \
            --file apps/api/Dockerfile --target production .

      - name: Build & Push Worker
        run: |
          az acr build --registry ${{ secrets.ACR_NAME }} \
            --image edututor-worker:${{ github.sha }} \
            --file apps/api/Dockerfile --target worker .

      - name: Deploy API
        run: |
          az containerapp update \
            --name edututor-api \
            --resource-group rg-edututor-au-east \
            --image ${{ secrets.ACR_SERVER }}/edututor-api:${{ github.sha }}

      - name: Update Job Image
        run: |
          az containerapp job update \
            --name edututor-recompute-weekly \
            --resource-group rg-edututor-au-east \
            --image ${{ secrets.ACR_SERVER }}/edututor-worker:${{ github.sha }}
```

### 6.12 Path B Smoke Tests

Same as Section 5.12, substituting Azure Container App FQDN for the API and Static Web Apps URL for the frontend.

### 6.13 Path B Cost Summary

Recap from Section 4: **NZD $86–108/month** with full Azure Postgres. **NZD $62–79/month** with Supabase Free swap. Either approach hits the $80 budget if you swap Postgres.

---

## 7. Environment Variable Reference

Master table — single source of truth:

| Variable | Local dev | Path A (Fly) | Path B (Azure) | Notes |
|---|---|---|---|---|
| `DATABASE_URL` | `.env` | `fly secrets set` | KV → CA secretref | asyncpg dialect |
| `REDIS_URL` | `.env` | `fly secrets set` | KV → CA secretref | rediss:// in prod (Path A) |
| `NATS_URL` | `.env` | `fly secrets set` | KV → CA secretref | internal DNS |
| `OLLAMA_API_KEY` | `.env` | `fly secrets set` | KV → CA secretref | Pro tier token |
| `OLLAMA_HOST` | `.env` | `fly secrets set` | env-var | `https://ollama.com` |
| `ANTHROPIC_API_KEY` | `.env` | `fly secrets set` | KV → CA secretref | Optional fallback |
| `OPENAI_API_KEY` | `.env` | `fly secrets set` | KV → CA secretref | Tertiary fallback |
| `GEMINI_API_KEY` | `.env` | `fly secrets set` | KV → CA secretref | Tertiary fallback |
| `LANGFUSE_HOST` | `.env` | env-var | env-var | `https://cloud.langfuse.com` |
| `LANGFUSE_PUBLIC_KEY` | `.env` | `fly secrets set` | KV → CA secretref | |
| `LANGFUSE_SECRET_KEY` | `.env` | `fly secrets set` | KV → CA secretref | |
| `ENVIRONMENT` | `local` | env-var | env-var | `production` in cloud |
| `LOG_LEVEL` | `DEBUG` | env-var | env-var | `INFO` in cloud |
| `SESSION_COST_BUDGET_NZD` | `0.40` | env-var | env-var | |
| `STUDENT_A_ID`, `STUDENT_B_ID`, `PARENT_USER_ID` | `.env` | `fly secrets set` | KV → CA secretref | PII — never in source |
| `NEXT_PUBLIC_API_BASE` | `http://localhost:8000` | Vercel env-var | SWA appsetting | Build-time only |

---

## 8. Cost Monitoring & Alerts

### Path A

```bash
# Fly.io budget alert
fly orgs list                       # find org slug
# Then in dashboard → Billing → Budget Alerts → set NZD $40 monthly

# Upstash daily command limit
# Console → Database → Settings → Daily Command Limit → 500,000

# Ollama Pro session quota monitoring
# https://ollama.com/settings/usage shows concurrent session count + API calls
# No programmatic alert as of 2026-04 — check weekly during Phase A
```

### Path B

```bash
# Azure budget
az consumption budget create \
  --budget-name "edututor-phase-a" \
  --amount 70 \
  --category Cost \
  --time-grain Monthly \
  --resource-group rg-edututor-au-east \
  --notifications \
    "enabled=true,operator=GreaterThan,threshold=80,contactEmails=app@upon.co.nz" \
    "enabled=true,operator=GreaterThan,threshold=100,contactEmails=app@upon.co.nz"

# Per-Container-App resource alerts via Azure Monitor
# Set on edututor-api: CPU > 70%, Memory > 80%, Restarts > 3/hour
```

### Per-student cost tracking (both paths)

Tag every API request with `X-Student-ID` header → OpenTelemetry span attribute → Langfuse trace. Weekly per-student LLM cost is then derivable from Langfuse analytics. Sufficient for Phase A; refine into Grafana dashboards in Week 14 per the build roadmap.

---

## 9. Phase A → Phase B Migration

Only relevant if you start on Path A and migrate to Path B at productisation.

Migration sequence — designed for zero data loss over a single weekend:

1. **Provision Azure resources** (Section 6.3) — Bicep deployment runs in parallel to live Path A. No traffic impact.
2. **Database migration:**
   ```bash
   # Dump from Supabase
   pg_dump "$SUPABASE_URL" --no-owner --no-acl --schema=public -Fc -f /tmp/dump.pgdump

   # Restore to Azure Postgres
   pg_restore --host=$PG_HOST --username=edututor_admin --dbname=edututor \
     --no-owner --no-acl /tmp/dump.pgdump
   ```
3. **Redis migration** — none needed. Mastery cache is a projection of the event store; let it rebuild after cutover.
4. **Deploy API to Azure Container Apps** pointing at new Postgres. Leave Fly.io running as fallback.
5. **DNS cutover** — pre-reduce TTL on `api.edututor.co.nz` to 60s. Update CNAME to Azure Container App FQDN.
6. **Frontend** — Vercel still works for Phase B. Migrate to Static Web Apps only if school compliance demands single-cloud.
7. **Decommission Fly.io** after 48h stable on Azure: `fly apps destroy edututor-api edututor-worker edututor-nats`.

Total expected downtime: 0 (with TTL pre-reduction).

---

## 10. What's Deliberately Not Set Up Yet

| Item | Why deferred | Trigger to revisit |
|---|---|---|
| Web Application Firewall | Phase A traffic is 2-user pilot; WAF is overkill | Phase B onboarding ≥ 5 students |
| DDoS Standard tier | Same as WAF | Phase B if public marketing site launches |
| HA Postgres (Flex Server zone-redundant) | Adds ~USD $40-60/mo | Phase B SLA requirements |
| Multi-zone Redis (Standard / Premium) | Adds ~USD $50/mo | Phase B if mastery cache becomes critical-path |
| Managed NATS (Synadia Cloud) | Self-hosted is fine for Phase A | Phase B if event volume > 10K/day |
| Ollama Enterprise tier | Pro tier (3 concurrent) covers Phase A | Concurrent active sessions ≥ 3 sustained |
| Self-hosted Langfuse | Cloud free tier handles Phase A volume | LF events > 50K/month |
| Voice surface deployment (Node 22 edge) | Phase A is text-only per `03_BUILD_ROADMAP.md` | Phase B per roadmap |
| Multi-tenant isolation | Single household | Phase B cohort onboarding |
| Stripe billing integration | Personal use | Phase B productisation |
| WAF + DDoS for school B2B2C | Out of scope until Phase B | Phase 6 gate |

---

## Quick References

- **`07_PLATFORM_SAAS_REFERENCE.md`** — broader 2026 SaaS landscape (other projects).
- **`04_DEV_ENVIRONMENT_SETUP.md`** — local Docker Compose stack, runs through Phase 4.
- **`03_BUILD_ROADMAP.md` § Phase 5 Week 14** — when to execute this guide.
- **`05_CLAUDE_CODE_GUIDE.md`** — Claude Code workflows during build.
- **CLAUDE.md** — domain invariants and forbidden patterns.
