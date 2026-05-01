#!/usr/bin/env bash
# Destructive: drops and recreates the Supabase schema via Alembic.
# Does NOT delete data outside Alembic-managed tables. For a full project
# reset, use the Supabase dashboard → Settings → Database → Reset.
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  echo "No .env found. Aborting." >&2
  exit 1
fi
# shellcheck disable=SC1091
set -a
source .env
set +a

if [ -z "${DATABASE_URL:-}" ]; then
  echo "DATABASE_URL is unset. Aborting." >&2
  exit 1
fi

cat <<EOF

WARNING: this will run \`alembic downgrade base\` then \`alembic upgrade head\`
against the database referenced by DATABASE_URL in your .env.

Target host: $(echo "$DATABASE_URL" | sed -E 's|.*@([^/?]+).*|\1|')
Environment: ${ENVIRONMENT:-unknown}

EOF

read -r -p "Type 'reset' to continue: " confirm1
if [ "$confirm1" != "reset" ]; then
  echo "Aborted." >&2
  exit 1
fi
read -r -p "Last chance. Type the environment name (${ENVIRONMENT:-local}) to confirm: " confirm2
if [ "$confirm2" != "${ENVIRONMENT:-local}" ]; then
  echo "Aborted." >&2
  exit 1
fi

( cd apps/api && uv run alembic downgrade base && uv run alembic upgrade head )

echo "Schema reset complete."
