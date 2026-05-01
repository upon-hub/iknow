# EduTutor

Curriculum-aware learning OS for secondary students. **Phase A**: personal-use system for two pilot students (Y11 NCEA L1, Y9 foundation).

Full project context: [`docs/00_PROJECT_OVERVIEW.md`](docs/00_PROJECT_OVERVIEW.md). Build sequence: [`docs/03_BUILD_ROADMAP.md`](docs/03_BUILD_ROADMAP.md). Operating principles for contributors and Claude Code: [`CLAUDE.md`](CLAUDE.md).

---

## Phase 0 quickstart (Windows + Git Bash)

This repo runs **cloud data, local code**: Supabase + Upstash + Langfuse Cloud + Ollama Pro from day one; `apps/web` and `apps/api` run locally for fast iteration. No Docker.

### 1. Prerequisites

```powershell
# In PowerShell (run once per machine)
winget install --id Python.Python.3.12 -e
winget install --id OpenJS.NodeJS.LTS -e          # Node 22
winget install --id Astral.uv -e                  # uv (Python tooling)
winget install --id pnpm.pnpm -e                  # pnpm
winget install --id GitHub.cli -e                 # gh
winget install --id Vercel.Vercel -e              # vercel CLI (optional, only for first link)
# flyctl: see https://fly.io/docs/flyctl/install/
```

Verify:

```bash
# In Git Bash
python --version    # 3.12.x
node --version      # 22.x
pnpm --version      # 9+
uv --version
gh --version
flyctl version
```

### 2. Cloud accounts (one-time)

Follow [`docs/PHASE0_CLOUD_SETUP.md`](docs/PHASE0_CLOUD_SETUP.md) to provision Supabase, Upstash, Langfuse Cloud, Ollama Pro, Vercel, and Fly.io. Capture the resulting keys.

### 3. Configure `.env`

```bash
cp .env.example .env
# Open .env in your editor and paste in the keys from step 2.
```

### 4. Bootstrap

```bash
./scripts/bootstrap.sh
```

This runs `pnpm install`, `uv sync`, and `alembic upgrade head` against your Supabase database.

### 5. Run dev servers

```bash
# Terminal 1 — backend on http://localhost:8030
pnpm dev:api

# Terminal 2 — frontend on http://localhost:3030
pnpm dev:web
```

Open <http://localhost:3030>. The page should render `/healthz` JSON pulled from the API.

> **Why ports 3030 and 8030?** This machine runs three projects (kivity.app, nexpert, iknow.co.nz) in parallel. Port 3000 / 8000 are taken by other projects. Override per-machine via `WEB_PORT` and `API_PORT` in `.env` if needed.

---

## Common commands

```bash
# Lint, typecheck, test — backend
pnpm lint:api
pnpm typecheck:api
pnpm test:api

# Lint, typecheck, test — frontend
pnpm lint:web
pnpm typecheck:web
pnpm test:web

# DB migration after model change
cd apps/api && uv run alembic revision --autogenerate -m "describe change"
cd apps/api && uv run alembic upgrade head

# Reset Supabase schema (destructive, double-confirm)
./scripts/reset_remote_db.sh
```

---

## Deploy

- **Frontend (Vercel):** `git push` to any branch → Vercel preview deploy auto-runs. Merge to `main` → production deploy.
- **Backend (Fly.io):** `git push` to `main` → GitHub Actions runs `flyctl deploy`. PR branches don't auto-deploy the API; run `flyctl deploy --remote-only` manually from `apps/api/` if you need a staging push.

---

## Phase status

- **Phase 0** (Foundations): in progress.
- **Phase 1+:** see [`docs/03_BUILD_ROADMAP.md`](docs/03_BUILD_ROADMAP.md).
