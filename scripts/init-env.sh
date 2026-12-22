#!/usr/bin/env bash
# Creates .env on the live server, with fresh random secrets that exist nowhere else.
# Run once:  bash scripts/init-env.sh your-name.duckdns.org
set -euo pipefail
cd "$(dirname "$0")/.."

domain="${1:-}"
if [[ ! "$domain" =~ ^[a-z0-9.-]+\.[a-z]+$ ]]; then
  echo "Usage: bash scripts/init-env.sh your-name.duckdns.org   (no https://, no slash)"
  exit 1
fi
if [ -e .env ]; then
  echo ".env already exists, so nothing was changed."
  exit 1
fi

umask 077 # only this user may read the file
# The two test logins are public on purpose (they are listed in the README).
sed -e "s|^SITE_ADDRESS=.*|SITE_ADDRESS=$domain|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 24)|" \
    -e "s|^JWT_SECRET=.*|JWT_SECRET=$(openssl rand -hex 32)|" \
    -e "s|^CORS_ORIGINS=.*|CORS_ORIGINS=|" \
    -e "s|^ADMIN_PASSWORD=.*|ADMIN_PASSWORD=krik-admin-2026|" \
    -e "s|^DEMO_FAN_PASSWORD=.*|DEMO_FAN_PASSWORD=krik-fan-2026|" \
    .env.example > .env
printf '\n# Use the production settings for every "docker compose" command here\nCOMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml\n' >> .env

echo "Created .env for https://$domain"