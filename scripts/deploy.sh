#!/usr/bin/env bash
# Puts the latest code from GitHub on the live server.
# Run on the server:  bash scripts/deploy.sh
# Safe to repeat: it only restarts what has changed.
set -euo pipefail

# "Live" means the site answers over HTTPS and a fresh ball is arriving,
# not just that the containers have started.
check_live() {
  local site status age
  site="https://$(grep '^SITE_ADDRESS=' .env | cut -d= -f2)"
  echo "==> Checking $site (the first HTTPS certificate can take a minute)"
  sleep 5 # so that the last ball of the old worker no longer counts as fresh
  for _ in {1..40}; do
    status="$(curl -fsS --max-time 5 "$site/api/status" 2> /dev/null || true)"
    age="$(grep -oP '"lastBallAgeMs":\K[0-9]+' <<< "$status" || true)"
    if [[ "$status" == *'"db":true,"redis":true'* && -n "$age" && "$age" -lt 3000 ]]; then
      echo "$status"
      echo "==> Live: $site"
      return 0
    fi
    sleep 3
  done
  echo "==> NOT healthy after 2 minutes. Last status: ${status:-no answer}"
  docker compose ps -a
  docker compose logs --tail 15 worker caddy
  return 1
}

# Everything is inside functions, so bash has read the whole script before
# "git pull" possibly replaces this file.
main() {
  cd "$(dirname "$0")/.."
  if ! grep -q '^COMPOSE_FILE=.*docker-compose.prod.yml' .env 2>/dev/null; then
    echo "No production .env here. Run first: bash scripts/init-env.sh your-name.duckdns.org"
    exit 1
  fi

  echo "==> Getting the latest code"
  git pull --ff-only

  echo "==> Building"
  docker compose build

  echo "==> Database, Redis and migrations"
  docker compose up -d --wait postgres redis
  docker compose run --rm migrate

  # One API at a time, so the other one keeps answering. The pause gives Caddy
  # time to notice that the first one is back (it checks every 2 s).
  for api in api-1 api-2; do
    echo "==> $api"
    docker compose up -d --no-deps --wait "$api"
    sleep 5
  done

  echo "==> Worker and web server"
  docker compose up -d --no-deps worker caddy
  docker image prune -f > /dev/null

  check_live
}

main "$@"; exit