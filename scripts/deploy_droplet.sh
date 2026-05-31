#!/usr/bin/env bash
#
# EduTutor AI — provision a DigitalOcean droplet in Sydney and auto-deploy.
#
# Cheapest always-on option with AU/NZ data residency. Creates an Ubuntu 24.04
# droplet in SYD1, and a cloud-init script makes it clone this repo and run
# scripts/deploy_ubuntu.sh on first boot — so the box is live with no manual SSH.
#
# Prerequisites (run on YOUR machine, not a server):
#   1. doctl installed + authenticated:  https://docs.digitalocean.com/reference/doctl/how-to/install/
#        doctl auth init        (paste a DO API token)
#   2. An SSH key uploaded to DigitalOcean (doctl compute ssh-key list)
#
# Usage:
#   SSH_KEY_ID=12345678 ./scripts/deploy_droplet.sh
#   SSH_KEY_ID=12345678 ANTHROPIC_API_KEY=sk-ant-... SIZE=s-1vcpu-2gb ./scripts/deploy_droplet.sh
set -euo pipefail

# ---- config ---------------------------------------------------------------
NAME="${NAME:-edututor}"
REGION="${REGION:-syd1}"                 # Sydney — closest to NZ for data residency
SIZE="${SIZE:-s-1vcpu-1gb}"              # ~US$6/mo. Bump to s-1vcpu-2gb (~US$12) if builds OOM.
IMAGE="${IMAGE:-ubuntu-24-04-x64}"
BRANCH="${BRANCH:-claude/project-value-viability-UAqiP}"
REPO_URL="${REPO_URL:-https://github.com/upon-hub/iknow.git}"
ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-}"
SSH_KEY_ID="${SSH_KEY_ID:-}"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31m[x] %s\033[0m\n' "$*" >&2; exit 1; }

command -v doctl >/dev/null 2>&1 || die "doctl not found. Install it and run 'doctl auth init' first."
[[ -n "$SSH_KEY_ID" ]] || die "Set SSH_KEY_ID. List yours with: doctl compute ssh-key list"

# ---- cloud-init: runs once on first boot ----------------------------------
# Installs git, clones the repo, and hands off to the existing Ubuntu deploy script.
CLOUD_INIT="$(mktemp)"
trap 'rm -f "$CLOUD_INIT"' EXIT
cat > "$CLOUD_INIT" <<EOF
#cloud-config
package_update: true
packages: [git]
runcmd:
  - git clone --branch ${BRANCH} ${REPO_URL} /opt/edututor
  - ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY}" BRANCH="${BRANCH}" bash /opt/edututor/scripts/deploy_ubuntu.sh
EOF

# ---- create the droplet ---------------------------------------------------
say "Creating droplet '${NAME}' (${SIZE}, ${REGION})"
doctl compute droplet create "$NAME" \
  --region "$REGION" \
  --size "$SIZE" \
  --image "$IMAGE" \
  --ssh-keys "$SSH_KEY_ID" \
  --user-data-file "$CLOUD_INIT" \
  --wait

IP="$(doctl compute droplet get "$NAME" --format PublicIPv4 --no-header)"
say "Droplet up at ${IP}"

cat <<EOF

------------------------------------------------------------------
Droplet '${NAME}' is provisioning EduTutor. First boot installs Docker
and builds the image — give it ~3–5 minutes, then:

  Open:   http://${IP}:8000
  SSH:    ssh root@${IP}
  Logs:   ssh root@${IP} 'cd /opt/edututor && docker compose logs -f'

For a real domain + automatic HTTPS, see docs/08_DEPLOYMENT.md (Caddy section)
and point an A record at ${IP}.

Cost: ~US\$6/mo for ${SIZE}. Destroy when done:
  doctl compute droplet delete ${NAME}
------------------------------------------------------------------
EOF
