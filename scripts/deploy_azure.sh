#!/usr/bin/env bash
#
# iKnow — AI Edu Tutor — deploy to Azure Container Apps in australiaeast (Sydney).
#
# This is the PRODUCTISATION target (roadmap Week 14), not the cheapest option.
# Use it when you need AU data residency at scale; for 1–2 students a DigitalOcean
# droplet (scripts/deploy_droplet.sh) is simpler and cheaper.
#
# Prerequisites (on YOUR machine):
#   - Azure CLI:  https://learn.microsoft.com/cli/azure/install-azure-cli
#   - az login
#   - containerapp extension (script installs it if missing)
#
# Usage:
#   ./scripts/deploy_azure.sh
#   ANTHROPIC_API_KEY=sk-ant-... ./scripts/deploy_azure.sh
set -euo pipefail

# ---- config ---------------------------------------------------------------
RG="${RG:-rg-iknow}"
LOCATION="${LOCATION:-australiaeast}"     # Sydney — NZ data residency
ENV_NAME="${ENV_NAME:-iknow-env}"
APP_NAME="${APP_NAME:-iknow}"
SHARE_NAME="${SHARE_NAME:-iknowdata}"
STORAGE_MOUNT="${STORAGE_MOUNT:-iknow-storage}"
ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-}"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
command -v az >/dev/null 2>&1 || { echo "Azure CLI 'az' not found."; exit 1; }

say "Ensuring containerapp extension + providers"
az extension add --name containerapp --upgrade -y >/dev/null 2>&1 || true
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait

say "Resource group ${RG} in ${LOCATION}"
az group create -n "$RG" -l "$LOCATION" -o none

# ---- build + deploy from source (uses apps/api/Dockerfile, repo-root context)
# `az containerapp up` builds the image (ACR), creates the env, and deploys.
say "Building and deploying ${APP_NAME} (this builds the image in the cloud)"
az containerapp up \
  --name "$APP_NAME" \
  --resource-group "$RG" \
  --location "$LOCATION" \
  --environment "$ENV_NAME" \
  --source . \
  --ingress external \
  --target-port 8000 \
  -o none

# ---- persistent storage for the event store -------------------------------
# Container Apps filesystems are ephemeral; mount Azure Files so events survive
# revisions. Create a storage account + share and attach it at /app/apps/api/data.
STORAGE_ACCT="iknow$(echo "$RG" | md5sum | cut -c1-8)"
say "Provisioning Azure Files share for the event store (${STORAGE_ACCT}/${SHARE_NAME})"
az storage account create -g "$RG" -n "$STORAGE_ACCT" -l "$LOCATION" \
  --sku Standard_LRS -o none
KEY="$(az storage account keys list -g "$RG" -n "$STORAGE_ACCT" --query '[0].value' -o tsv)"
az storage share create --account-name "$STORAGE_ACCT" --account-key "$KEY" \
  --name "$SHARE_NAME" -o none

az containerapp env storage set \
  --name "$ENV_NAME" -g "$RG" \
  --storage-name "$STORAGE_MOUNT" \
  --azure-file-account-name "$STORAGE_ACCT" \
  --azure-file-account-key "$KEY" \
  --azure-file-share-name "$SHARE_NAME" \
  --access-mode ReadWrite -o none

say "Attaching the volume at /app/apps/api/data"
# The volume mount is applied via the Portal or an `az containerapp update --yaml`
# patch depending on CLI version — see docs/08_DEPLOYMENT.md (Option F).
echo "  (If the volume mount needs manual confirmation, see docs/08_DEPLOYMENT.md)"

# ---- secrets --------------------------------------------------------------
if [[ -n "$AZURE_FOUNDRY_API_KEY" ]]; then
  say "Setting AZURE_FOUNDRY_API_KEY secret (live Azure Foundry grading)"
  az containerapp secret set -n "$APP_NAME" -g "$RG" \
    --secrets azure-foundry-key="$AZURE_FOUNDRY_API_KEY" -o none
  az containerapp update -n "$APP_NAME" -g "$RG" \
    --set-env-vars "AZURE_FOUNDRY_API_KEY=secretref:azure-foundry-key" \
                   "AZURE_FOUNDRY_BASE_URL=${AZURE_FOUNDRY_BASE_URL:-https://aifunday.services.ai.azure.com/openai/v1}" -o none
elif [[ -n "$ANTHROPIC_API_KEY" ]]; then
  say "Setting ANTHROPIC_API_KEY secret (live Claude grading)"
  az containerapp secret set -n "$APP_NAME" -g "$RG" \
    --secrets anthropic-key="$ANTHROPIC_API_KEY" -o none
  az containerapp update -n "$APP_NAME" -g "$RG" \
    --set-env-vars "ANTHROPIC_API_KEY=secretref:anthropic-key" -o none
fi

FQDN="$(az containerapp show -n "$APP_NAME" -g "$RG" \
  --query properties.configuration.ingress.fqdn -o tsv)"
say "Deployed: https://${FQDN}"
echo "  Health: https://${FQDN}/api/health"
echo "  Tear down everything:  az group delete -n ${RG} --yes"
