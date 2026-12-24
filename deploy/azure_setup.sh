#!/usr/bin/env bash
# Run once on a fresh Ubuntu 24.04 Azure VM:  bash deploy/azure_setup.sh
# Needs: DOMAIN (e.g. ndr-shive.indiasouthcentral.cloudapp.azure.com) exported first.
set -euo pipefail
: "${DOMAIN:?export DOMAIN=your-vm-dns-name first}"
sudo apt-get update -y && sudo apt-get install -y docker.io docker-compose-v2 git
sudo systemctl enable --now docker
[ -f .env ] || { cp .env.example .env; echo "Edit .env (TMS_API_KEY, CONSOLE_PASSWORD, optional ANTHROPIC_API_KEY) then re-run."; exit 1; }
cd deploy && sudo DOMAIN="$DOMAIN" docker compose up -d --build
echo "Up at https://$DOMAIN  (first HTTPS certificate can take a minute)"
