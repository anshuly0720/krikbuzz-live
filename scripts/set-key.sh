#!/usr/bin/env bash
# Puts an API key into .env on the server, without showing it on the screen.
# Run:  bash scripts/set-key.sh GEMINI_API_KEY
#       bash scripts/set-key.sh GROQ_API_KEY
# Then: bash scripts/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."

name="${1:-}"
# A list of the provider's models is free and needs a working key, so it is a good test
case "$name" in
  GEMINI_API_KEY) test_url=https://generativelanguage.googleapis.com/v1beta/openai/models ;;
  GROQ_API_KEY) test_url=https://api.groq.com/openai/v1/models ;;
  *)
    echo "Usage: bash scripts/set-key.sh GEMINI_API_KEY   (or GROQ_API_KEY)"
    exit 1
    ;;
esac
if [ ! -f .env ]; then
  echo "No .env here. Run first: bash scripts/init-env.sh your-name.duckdns.org"
  exit 1
fi

read -rsp "Paste the $name (nothing will be shown), then press Enter: " key
echo
key="$(tr -d '[:space:]' <<< "$key")"
# Because nothing is shown, it is easy to paste twice. Then both halves are the same.
half=$((${#key} / 2))
if ((${#key} % 2 == 0)) && [ "${key:0:half}" = "${key:half}" ]; then
  key="${key:0:half}"
  echo "It was pasted twice, so only the first copy is used."
fi
if [[ ! "$key" =~ ^[A-Za-z0-9._-]{20,}$ ]]; then
  echo "That doesn't look like a key (${#key} characters). Nothing was changed."
  exit 1
fi

# The key goes in through standard input, so it never appears in the list of processes
answer="$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 -K - "$test_url" \
  <<< "header = \"Authorization: Bearer $key\"" || true)"
case "$answer" in
  200) echo "The key works." ;;
  400 | 401 | 403)
    echo "The provider refused this key (answer $answer). Nothing was changed."
    exit 1
    ;;
  *) echo "Could not test the key (answer $answer). Saving it anyway." ;;
esac

# Written to a new file first: if anything goes wrong, the old .env is still complete
umask 077
grep -v "^$name=" .env > .env.new || true
printf '%s=%s\n' "$name" "$key" >> .env.new
mv .env.new .env
echo "Saved $name (${#key} characters). Now run: bash scripts/deploy.sh"
