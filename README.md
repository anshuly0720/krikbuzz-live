# Krikbuzz Live

A real-time cricket match centre: live scoreboard, ball-by-ball feed, AI commentary, over predictions with a leaderboard, fan chat and "Ask the match".

A simulator plays an endless T20 between two made-up teams, so the match with id `demo` is always live.

> Work in progress, built 21–26 Dec 2026.

## Live link
_Coming on Day 2._

## Test logins
These are created automatically at startup (local setup, from `.env.example`):

| Role | Email | Password |
|---|---|---|
| Admin | `admin@example.com` | `change-me` |
| Fan | `fan@example.com` | `change-me` |

## Quick start (local)
1. Copy the settings file: `cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`)
2. `docker compose up -d --build`
3. Open http://localhost:8080. API docs: http://localhost:8080/api/docs

## Feature status

| | Feature | Status |
|---|---|---|
| M1 | Auth and roles | ✅ API done, login pages to come |
| M2 | Live feed and scoreboard | ✅ API done, screen to come |
| M3 | Realtime and reconnect replay | 🟡 Replay over HTTP works, WebSocket to come |
| M4 | Predictions and leaderboard | 🟡 Overs lock on their first ball, the rest to come |
| M5 | Fan chat | ❌ |
| M6 | AI commentary and Ask the match | ❌ |
| M7 | Product quality | ❌ |
| G1 | Two WebSocket instances with Redis | 🟡 Two API instances running, WebSocket to come |
| G2 | AI innings summary | ❌ |
| Bonus | Offline PWA, wicket push, voice Ask | ❌ |

## Tests
Run these from `backend/`:

```bash
uv run pytest                  # unit tests: scoring rules, simulator, security
uv run pytest tests/contract   # contract tests against the running stack (localhost:8080)
```

To run the contract tests against another server, set `BASE_URL`. CI runs both sets on every push.

## API decisions
Where the brief left something open, this is what we chose:

- **Overs count from 0.** The first over is `over: 0`, and its balls show as 0.1 to 0.6. Balls and predictions use the same numbering.
- **`ball` is the number of legal balls bowled in the over so far**, so a wide or no-ball repeats the previous number.
- **`seq` never goes back**, not even when a new match starts.
- **Only the current match is kept.** The previous match's balls are deleted 60 seconds after a new one starts, so `since=0` always returns a small, fast reply (about 260 balls at most).
- **A negative `since` means 0.** A `since` that isn't a whole number returns 422.
- **Status codes:** signup 201, duplicate email 409, bad login or missing token 401, not an admin 403, invalid input 422, too many requests 429 with `Retry-After`.
- **Every signup is a fan.** A `role` in the signup body is ignored.
- **`POST /simulate` with no body bowls the next ball at once.** Because the admin login above is public, a pause ends by itself after 60 seconds and is allowed once every 10 minutes.
- **After a run-out, the new batter takes the end of the player who is out.** This is a small simplification of the real rule.

## Docs
- [ARCHITECTURE.md](ARCHITECTURE.md): diagrams, data model, trade-offs
- [docs/DEVLOG.md](docs/DEVLOG.md): what was built each day and why