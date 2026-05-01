#!/usr/bin/env bash
# Phase 0 bootstrap. Cloud-data, no Docker. Run from repo root in Git Bash.
set -euo pipefail

cd "$(dirname "$0")/.."

echo "==> Checking prerequisites"
missing=0
for cmd in pnpm uv node python; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "  MISSING: $cmd"
    missing=1
  fi
done
if [ $missing -eq 1 ]; then
  echo
  echo "Install missing tools per README.md § Prerequisites, then retry."
  exit 1
fi

if [ ! -f .env ]; then
  echo "==> Creating .env from .env.example"
  cp .env.example .env
  echo
  echo "  .env created. Fill in cloud keys per docs/PHASE0_CLOUD_SETUP.md, then re-run."
  exit 1
fi

echo "==> Verifying required env vars"
# shellcheck disable=SC1091
set -a
source .env
set +a
required=(OLLAMA_API_KEY DATABASE_URL REDIS_URL LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY)
unset_vars=()
for var in "${required[@]}"; do
  if [ -z "${!var:-}" ]; then
    unset_vars+=("$var")
  fi
done
if [ ${#unset_vars[@]} -gt 0 ]; then
  echo "  Missing required values in .env:"
  for v in "${unset_vars[@]}"; do echo "    - $v"; done
  echo "  See docs/PHASE0_CLOUD_SETUP.md."
  exit 1
fi

echo "==> Installing JS deps (pnpm install)"
pnpm install

echo "==> Installing Python deps (uv sync)"
uv sync --directory apps/api

echo "==> Applying Alembic migrations to Supabase"
( cd apps/api && uv run alembic upgrade head )

echo
echo "Bootstrap complete."
echo
echo "Run dev servers in two terminals:"
echo "  pnpm dev:api    # http://localhost:8030"
echo "  pnpm dev:web    # http://localhost:3030"
