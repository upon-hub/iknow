# Phase 0 Cloud Setup

One-time manual provisioning. Each step requires a browser login and produces values that go into `.env` (or platform-managed secrets stores). Total time: ~30 minutes if you start without accounts; ~10 minutes if you already have logins.

---

## 1. Supabase (Postgres + pgvector)

1. Create account at <https://supabase.com>.
2. **New project** →
   - Name: `edututor-phase-a`
   - Region: **`ap-southeast-2` (Sydney)** — required for NZ data residency
   - Pricing: **Free**
   - Strong DB password (save to a password manager).
3. Wait ~2 min for provisioning.
4. Open **SQL Editor** → run:

   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   ```

5. **Settings → Database → Connection string → URI** — copy the **"Connection pooling"** URL (port 6543, mode "Transaction"). This is the asyncpg-compatible URL.
6. Replace the driver scheme: `postgresql://...` → `postgresql+asyncpg://...`. Append `?sslmode=require` if not present.
7. Paste into `.env` as `DATABASE_URL`.

> **Why pooler URL?** Free tier has tight connection limits. The pooler (PgBouncer) lets us hold many short-lived connections from `apps/api` without exhausting the DB.

---

## 2. Upstash Redis

1. Create account at <https://upstash.com>.
2. **Create Database** →
   - Name: `edututor-phase-a-redis`
   - Type: **Regional**
   - Region: **`ap-southeast-1` (Singapore)** — closest available to Sydney; `ap-southeast-2` not yet offered for Redis. Latency penalty is acceptable for Phase A cache use.
   - TLS: **Enabled**
   - Eviction: **allkeys-lru**
3. From the database page, copy the **`UPSTASH_REDIS_REST_URL`** equivalent in `rediss://` form (Connect → Node.js → ioredis tab shows the full `rediss://default:<password>@<host>:<port>` URL).
4. Paste into `.env` as `REDIS_URL`.

---

## 3. Langfuse Cloud

1. Create account at <https://cloud.langfuse.com>.
2. **New Project** → name `edututor-phase-a`.
3. **Settings → API Keys → Create new keys**.
4. Paste into `.env`:
   - `LANGFUSE_HOST=https://cloud.langfuse.com`
   - `LANGFUSE_PUBLIC_KEY=pk-lf-...`
   - `LANGFUSE_SECRET_KEY=sk-lf-...`

---

## 4. Ollama Cloud Pro

1. Subscribe at <https://ollama.com> (USD $20/mo Pro plan, multi-agent routing).
2. **Settings → API Keys → Generate**.
3. Paste into `.env`:
   - `OLLAMA_API_KEY=...`
   - `OLLAMA_HOST=https://ollama.com` (already in `.env.example`).

> **Capacity ceiling:** Pro tier = 3 concurrent inference streams. Phase A workload (2 students) fits with 1 slot of headroom. If concurrent active sessions go ≥ 3 sustained, upgrade or activate Anthropic fallback.

---

## 5. Vercel (frontend hosting)

```bash
# In Git Bash, from repo root
cd apps/web
vercel link
# Select: link to a new project → name "edututor-web" → confirm root directory "apps/web"
```

In the Vercel dashboard for the new project:

1. **Settings → General → Root Directory** → `apps/web`
2. **Settings → Environment Variables**:
   - `NEXT_PUBLIC_API_BASE` = (your Fly.io URL once created — placeholder for now: `https://edututor-api.fly.dev`)
3. **Settings → Git** → connect to your GitHub repo. Vercel auto-deploys every PR (preview) and `main` (production) from this point on.

---

## 6. Fly.io (backend hosting)

```bash
# In Git Bash, from apps/api/
flyctl auth login
flyctl launch --no-deploy --region syd --name edututor-api
# Accept the generated fly.toml (we have a custom one committed; flyctl will ask to overwrite — say NO)
```

Set production secrets (one-off; Fly stores these encrypted):

```bash
flyctl secrets set \
  OLLAMA_API_KEY="..." \
  OLLAMA_HOST="https://ollama.com" \
  DATABASE_URL="postgresql+asyncpg://..." \
  REDIS_URL="rediss://..." \
  LANGFUSE_HOST="https://cloud.langfuse.com" \
  LANGFUSE_PUBLIC_KEY="pk-lf-..." \
  LANGFUSE_SECRET_KEY="sk-lf-..." \
  ENVIRONMENT="production" \
  LOG_LEVEL="INFO"
```

For GitHub Actions to deploy on push to `main`, add a Fly deploy token to the repo:

```bash
flyctl tokens create deploy -x 8760h    # 1 year
# Copy the output. In GitHub: repo → Settings → Secrets and variables → Actions →
# New repository secret → name "FLY_API_TOKEN", value = the token.
```

---

## Verify

After all six are provisioned and `.env` populated, run:

```bash
./scripts/bootstrap.sh
pnpm dev:api    # in one terminal
curl http://localhost:8030/healthz
# Expect: {"db":"ok","redis":"ok","llm":"ok"}
curl http://localhost:8030/llm-smoke
# Expect: {"model":"qwen3:8b","response":"<some text>"}
# Then check Langfuse Cloud → your project → Traces — the smoke call should appear.
```

If `db` or `redis` reports `error`, double-check the `?sslmode=require` (Supabase) and `rediss://` (Upstash, note the double `s`) in `.env`.

---

## Cost expectation (Phase A, 2 students)

| Service | Tier | Approx NZD/mo |
|---|---|---|
| Supabase | Free | $0 |
| Upstash Redis | Free | $0 |
| Langfuse Cloud | Free | $0 |
| Vercel | Hobby | $0 |
| Fly.io | shared-cpu-1x@512mb, scale-to-zero | $1–5 |
| Ollama Cloud Pro | USD $20/mo | ~$33 |
| **Total** | | **~$34–38** |

Well under the NZD $80/mo Phase A budget locked in `00_PROJECT_OVERVIEW.md`.
