# Krikbuzz Live

A real-time cricket match centre: live scoreboard, ball-by-ball feed, AI commentary, over predictions with a leaderboard, fan chat and "Ask the match".

A simulator plays an endless T20 between two made-up teams, so the match with id `demo` is always live.

> Work in progress, built 21–26 Dec 2026.

## Live link
**https://krikbuzz-live.duckdns.org**

API docs: https://krikbuzz-live.duckdns.org/api/docs

## Test logins
These are created automatically at startup:

| Role | Email | Password (live site) | Password (local setup) |
|---|---|---|---|
| Admin | `admin@example.com` | `krik-admin-2026` | `change-me` |
| Fan | `fan@example.com` | `krik-fan-2026` | `change-me` |

## Quick start (local)
1. Copy the settings file: `cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`)
2. `docker compose up -d --build`
3. Open http://localhost:8080. API docs: http://localhost:8080/api/docs

## Deploying
You need a Linux server with Docker, ports 80 and 443 open, and a domain that points to it.

```bash
git clone https://github.com/anshuly0720/krikbuzz-live.git
cd krikbuzz-live
bash scripts/init-env.sh your-name.duckdns.org   # once: creates .env with random secrets
bash scripts/deploy.sh                           # now and after every push
```

Caddy gets the HTTPS certificate by itself. An update restarts one API instance at a time, and the script only reports success once a fresh ball is coming through.

## Feature status

| | Feature | Status |
|---|---|---|
| M1 | Auth and roles | ✅ |
| M2 | Live feed and scoreboard | ✅ |
| M3 | Realtime and reconnect replay | ✅ |
| M4 | Predictions and leaderboard | ✅ |
| M5 | Fan chat | 🟡 Live chat, rate limit and word filter are done, the AI check is to come |
| M6 | AI commentary and Ask the match | ❌ |
| M7 | Product quality | 🟡 Mobile layout, dark mode, error states and keyboard use are done for the finished screens |
| G1 | Two WebSocket instances with Redis | ✅ |
| G2 | AI innings summary | ❌ |
| Bonus | Offline PWA, wicket push, voice Ask | ❌ |

## Tests
Run these from `backend/`:

```bash
uv run pytest                  # unit tests: scoring rules, simulator, replay, points, word filter
uv run pytest tests/contract   # contract tests against the running stack (localhost:8080)
```

The website has its own tests, run from `web/`:

```bash
npm test                       # scorecard, reconnecting, predictions and wording
```

The website works out the scorecard from the balls by itself. Its tests compare that with scorecards made by the Python rules (`backend/scripts/web_fixture.py`), so the two can't drift apart.

To run the contract tests against another server, set `BASE_URL` and `ADMIN_PASSWORD`. CI runs both sets on every push.

## Load test
50 fans watch the live site for two minutes. Halfway, 10 of them drop out for 6 seconds and come back asking for what they missed. Measured on 22 Dec 2026, from the ball's timestamp on the server until the fan has it:

| Where the fans were | Typical delay | 95% of balls within | Slowest | Missing, doubled or out of order |
|---|---|---|---|---|
| A laptop at home in India | 37 ms | 48 ms | 338 ms | 0 |
| On the server itself | 16 ms | 21 ms | 29 ms | 0 |

**500 fans**, arriving within 10 seconds (run on the server itself): again nobody missed a ball, but 95% of the balls took up to 1.2 seconds. The small server (2 shared CPU cores, which the test was using too) gets busy while many fans connect at once.

The first runs from the laptop were slower, with one or two balls about 2 seconds late for everyone. The laptop was short of memory, and in a later report we could see the test script itself freeze, so that is the likely cause.

All reports are in [loadtest/results](loadtest/results). To run it yourself, from `backend/`:

```bash
uv run python ../loadtest/ws_fanout.py --url https://krikbuzz-live.duckdns.org --clients 50
```

## API decisions
Where the brief left something open, this is what we chose:

- **Overs count from 0.** The first over is `over: 0`, and its balls show as 0.1 to 0.6. Balls and predictions use the same numbering.
- **`ball` is the number of legal balls bowled in the over so far**, so a wide or no-ball repeats the previous number.
- **`seq` never goes back**, not even when a new match starts.
- **Only the current match is kept.** The previous match's balls are deleted 60 seconds after a new one starts, so `since=0` always returns a small, fast reply (about 260 balls at most).
- **A negative `since` means 0.** A `since` that isn't a whole number returns 422.
- **Status codes:** signup 201, duplicate email 409, bad login or missing token 401, not an admin 403, invalid input 422, too many requests 429 with `Retry-After`.
- **The WebSocket needs no login.** With `since`, the first messages are the missed balls, then `hello`, then live balls. Without it, a new fan gets `hello` and the current scorecard first.
- **Only messages with `"type": "ball"` have a `seq`.** Other types, such as `hello` and `viewers`, can arrive in between.
- **WebSocket close codes:** 4404 unknown match, 4400 bad `since`, 4408 the connection was too slow (reconnect with your last `seq` and nothing is lost).
- **Every signup is a fan.** A `role` in the signup body is ignored.
- **`POST /simulate` with no body bowls the next ball at once.** Because the admin login above is public, a pause ends by itself after 60 seconds and is allowed once every 10 minutes.
- **"3 points for the next one"** means the range next to the right one. If an over goes for 7 runs, "0 to 5" and "11+" both get 3 points. If it goes for 2, only "6 to 10" does.
- **An over's runs include extras**, as on the scoreboard. If the innings ends in the middle of an over, that over counts with the runs it has.
- **An over closes with its first ball.** Predicting it later returns 409 `over_locked`, a second prediction 409 `duplicate`, and an over or range that doesn't exist 422. Any over that hasn't started can be predicted, in both innings; the website offers the next one.
- **The first over of a match can't be predicted**, because the balls never pause between two matches.
- **Overs that are never bowled give no points.** Their predictions become `void`, for example when the chase ends early.
- **The leaderboard counts all matches played so far.** Equal points: more exact hits first, then whoever predicted first. It returns the best 50, and the website shows 10 plus your own place.
- **`GET /api/matches/{id}/predictions`** (logged in) returns your own predictions in the current match and your place. We added it for the website.
- **Chat:** 1 to 280 characters, 5 messages per 10 seconds for each fan. Blocked messages count too. The sixth returns 429 with `Retry-After`, and a blocked one 422 with `code: "moderated"` and a `reason`.
- **`GET /api/matches/{id}/chat?limit=50`** returns the latest messages, oldest first. Reading needs no login.
- **After a run-out, the new batter takes the end of the player who is out.** This is a small simplification of the real rule.

## Docs
- [ARCHITECTURE.md](ARCHITECTURE.md): diagrams, data model, trade-offs
- [docs/DEVLOG.md](docs/DEVLOG.md): what was built each day and why
