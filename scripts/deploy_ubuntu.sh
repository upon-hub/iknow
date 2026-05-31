#!/usr/bin/env bash
#
# EduTutor AI — one-shot deploy for an Ubuntu box (e.g. a Hyper-V VM on Windows).
#
# Idempotent: safe to re-run. Installs Docker if missing, builds the image, and
# brings the app up as a restart-on-boot service on port 8000. Zero external infra.
#
# Usage (run ON the Ubuntu VM, from anywhere):
#   curl -fsSL https://raw.githubusercontent.com/upon-hub/iknow/<branch>/scripts/deploy_ubuntu.sh | bash
# or, if you've already cloned the repo:
#   sudo bash scripts/deploy_ubuntu.sh
#
# Optional env:
#   ANTHROPIC_API_KEY=sk-ant-...   # enables live Claude grading (omit for offline demo)
#   PORT=8000                      # host port to expose (default 8000)
#   REPO_URL=...                   # override clone URL
#   BRANCH=...                     # override branch
set -euo pipefail

# ---- config ---------------------------------------------------------------
REPO_URL="${REPO_URL:-https://github.com/upon-hub/iknow.git}"
BRANCH="${BRANCH:-claude/project-value-viability-UAqiP}"
APP_DIR="${APP_DIR:-/opt/edututor}"
PORT="${PORT:-8000}"
ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-}"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[!] %s\033[0m\n' "$*"; }

# ---- must be root (for apt + docker install) ------------------------------
if [[ $EUID -ne 0 ]]; then
  warn "Re-running with sudo..."
  exec sudo -E bash "$0" "$@"
fi

# ---- 1. base packages -----------------------------------------------------
say "Updating apt and installing prerequisites"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y ca-certificates curl git gnupg lsb-release

# ---- 2. Docker (official repo) if not present -----------------------------
if ! command -v docker >/dev/null 2>&1; then
  say "Installing Docker Engine + Compose plugin"
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
    | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  systemctl enable --now docker
else
  say "Docker already installed: $(docker --version)"
fi

# ---- 3. clone or update the repo ------------------------------------------
if [[ -d "$APP_DIR/.git" ]]; then
  say "Updating existing checkout in $APP_DIR"
  git -C "$APP_DIR" fetch origin "$BRANCH"
  git -C "$APP_DIR" checkout "$BRANCH"
  git -C "$APP_DIR" pull --ff-only origin "$BRANCH"
elif [[ -f "$(dirname "$0")/../docker-compose.yml" ]]; then
  # Script was run from inside an existing clone.
  APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
  say "Using current checkout at $APP_DIR"
else
  say "Cloning $REPO_URL ($BRANCH) into $APP_DIR"
  git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
fi

# ---- 4. write the env file (key optional) ---------------------------------
ENV_FILE="$APP_DIR/.env"
if [[ -n "$ANTHROPIC_API_KEY" ]]; then
  say "Writing ANTHROPIC_API_KEY to $ENV_FILE (live Claude grading)"
  printf 'ANTHROPIC_API_KEY=%s\n' "$ANTHROPIC_API_KEY" > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
else
  say "No ANTHROPIC_API_KEY given — running in offline demo mode"
  printf 'ANTHROPIC_API_KEY=\n' > "$ENV_FILE"
fi

# ---- 5. build + run via compose -------------------------------------------
say "Building and starting the container (port $PORT)"
cd "$APP_DIR"
PORT="$PORT" docker compose up -d --build

# ---- 6. wait for health ---------------------------------------------------
say "Waiting for the app to become healthy"
ok=0
for _ in $(seq 1 30); do
  if curl -fsS "http://localhost:${PORT}/api/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 2
done

IP="$(hostname -I | awk '{print $1}')"
if [[ "$ok" -eq 1 ]]; then
  say "EduTutor is UP"
  echo "   Local:   http://localhost:${PORT}"
  echo "   On LAN:  http://${IP}:${PORT}   (reach this from your Windows host)"
  curl -fsS "http://localhost:${PORT}/api/health"; echo
else
  warn "App did not report healthy in time. Check logs:"
  echo "   cd $APP_DIR && docker compose logs --tail=50"
  exit 1
fi

cat <<EOF

------------------------------------------------------------------
Done. Useful commands (run in $APP_DIR):
  docker compose logs -f          # tail logs
  docker compose restart          # restart
  docker compose down             # stop
  docker compose up -d --build    # redeploy after 'git pull'

The container restarts automatically on reboot (restart: unless-stopped).
Event data persists in the 'edututor_data' Docker volume across restarts.

To enable live Claude grading later:
  echo 'ANTHROPIC_API_KEY=sk-ant-...' > $APP_DIR/.env
  cd $APP_DIR && docker compose up -d
------------------------------------------------------------------
EOF
