#!/usr/bin/env bash
# Deploy BuildSignal to Azure App Service on the FREE F1 Linux plan.
#
# Creates exactly three things, all free:
#   1. a resource group (a folder for resources; free)
#   2. an App Service plan with SKU F1 (Free: 60 CPU min/day, 1 GB RAM; it stops at its quota, it never bills)
#   3. one web app (Python 3.12) running the zip from deploy/azure/build_package.sh
# It does NOT create a container registry, Application Insights, Log Analytics, storage accounts or databases.
# The script aborts if the plan is anything other than F1.
#
# Usage:  AZURE_SUBSCRIPTION=<subscription id> APP_NAME=buildsignal-yourname ./deploy/azure/deploy_f1.sh
# Optional: RESOURCE_GROUP (default buildsignal-rg), LOCATION (default westus; student subscriptions only allow some regions), PLAN_NAME (default buildsignal-f1-plan)
set -euo pipefail

: "${APP_NAME:?Set APP_NAME to a globally unique name, e.g. APP_NAME=buildsignal-yourname}"
: "${AZURE_SUBSCRIPTION:?Set AZURE_SUBSCRIPTION to the subscription id to deploy into (explicit, never implicit)}"
az account set --subscription "$AZURE_SUBSCRIPTION"
RESOURCE_GROUP="${RESOURCE_GROUP:-buildsignal-rg}"
LOCATION="${LOCATION:-westus}"
PLAN_NAME="${PLAN_NAME:-buildsignal-f1-plan}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ZIP="$ROOT/dist-azure/buildsignal-azure.zip"

echo "==> Subscription: $(az account show --query name -o tsv)"
echo "==> Building package"
"$ROOT/deploy/azure/build_package.sh"

echo "==> Resource group $RESOURCE_GROUP ($LOCATION)"
az group create --name "$RESOURCE_GROUP" --location "$LOCATION" --tags project=buildsignal cost=free-tier -o none

existing_sku="$(az appservice plan show -g "$RESOURCE_GROUP" -n "$PLAN_NAME" --query sku.name -o tsv 2>/dev/null || true)"
if [[ -n "$existing_sku" && "$existing_sku" != "F1" ]]; then
  echo "ABORT: plan $PLAN_NAME exists with paid SKU '$existing_sku'. Refusing to deploy." >&2
  exit 1
fi
if [[ -z "$existing_sku" ]]; then
  echo "==> App Service plan $PLAN_NAME (SKU F1 = Free)"
  az appservice plan create -g "$RESOURCE_GROUP" -n "$PLAN_NAME" --is-linux --sku F1 -l "$LOCATION" -o none
fi
sku="$(az appservice plan show -g "$RESOURCE_GROUP" -n "$PLAN_NAME" --query sku.name -o tsv)"
[[ "$sku" == "F1" ]] || { echo "ABORT: plan SKU is '$sku', expected F1." >&2; exit 1; }

if ! az webapp show -g "$RESOURCE_GROUP" -n "$APP_NAME" -o none 2>/dev/null; then
  echo "==> Web app $APP_NAME (Python 3.12)"
  az webapp create -g "$RESOURCE_GROUP" -p "$PLAN_NAME" -n "$APP_NAME" --runtime "PYTHON:3.12" -o none
fi

echo "==> Configuration"
az webapp config appsettings set -g "$RESOURCE_GROUP" -n "$APP_NAME" -o none --settings \
  SCM_DO_BUILD_DURING_DEPLOYMENT=true \
  BUILDSIGNAL_ENVIRONMENT=azure-demo \
  BUILDSIGNAL_SERVE_FRONTEND=true \
  BUILDSIGNAL_AI_ENABLED=false \
  BUILDSIGNAL_MAX_UPLOAD_MB=2 \
  BUILDSIGNAL_DATABASE_URL="sqlite:////tmp/buildsignal/buildsignal.db" \
  BUILDSIGNAL_UPLOAD_DIR="/tmp/buildsignal/uploads" \
  BUILDSIGNAL_CORS_ORIGINS="https://${APP_NAME}.azurewebsites.net"
az webapp config set -g "$RESOURCE_GROUP" -n "$APP_NAME" -o none \
  --startup-file "bash backend/scripts/azure_startup.sh" --ftps-state Disabled
az webapp update -g "$RESOURCE_GROUP" -n "$APP_NAME" --https-only true -o none

echo "==> Deploying $ZIP (Azure installs requirements.txt; this takes a few minutes on F1)"
az webapp deploy -g "$RESOURCE_GROUP" -n "$APP_NAME" --src-path "$ZIP" --type zip -o none

echo "==> Done: https://${APP_NAME}.azurewebsites.net"
echo "    Plan SKU: $(az appservice plan show -g "$RESOURCE_GROUP" -n "$PLAN_NAME" --query sku.name -o tsv) (F1 = Free)"
echo "    Remove everything later with: az group delete -n $RESOURCE_GROUP"
