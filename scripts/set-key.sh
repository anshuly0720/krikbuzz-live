#!/usr/bin/env bash
# Puts an API key into .env on the server, without showing it on the screen.
# Run:  bash scripts/set-key.sh GEMINI_API_KEY
#       bash scripts/set-key.sh GROQ_API_KEY
# Then: bash scripts/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."

name="${1:-}"
if [[ "$name" != GEMINI_API_KEY && "$name" != GROQ_API_KEY ]]; then
  echo "Usage: bash scripts/set-key.sh GEMINI_API_KEY   (or GROQ_API_KEY)"
  exit 1
fi
if [ ! -f .env ]; then
  echo "No .env here. Run first: bash scripts/init-env.sh your-name.duckdns.org"
  exit 1
fi

read -rsp "Paste the $name (nothing will be shown), then press Enter: " key
echo
key="$(tr -d '[:space:]' <<< "$key")"
if [[ ! "$key" =~ ^[A-Za-z0-9._-]{20,}$ ]]; then
  echo "That doesn't look like a key (${#key} characters). Nothing was changed."
  exit 1
fi

# Written to a new file first: if anything goes wrong, the old .env is still complete
umask 077
grep -v "^$name=" .env > .env.new || true
printf '%s=%s\n' "$name" "$key" >> .env.new
mv .env.new .env
echo "Saved $name (${#key} characters). Now run: bash scripts/deploy.sh"
