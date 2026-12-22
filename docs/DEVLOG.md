# Dev log

## Day 0 — Mon 21 Dec: skeleton with the production shape

| File | Why it exists |
|---|---|
| `.gitattributes` | Forces LF line endings in git, so files work inside Linux containers even though we develop on Windows. |
| `.gitignore` | Keeps secrets (`.env`), dependencies and build output out of git. |
| `.env.example` | Every setting the app needs, with safe placeholders. Copied to `.env`, which is never committed. |
| `README.md` | Overview, how to run it, test logins and feature status (filled in as we go). |
| `ARCHITECTURE.md` | System design: diagram, data model, trade-offs (grows each day). |
| `docs/DEVLOG.md` | This file: what was built each day and why. |
| `docs/WALKTHROUGH.md` | Prepared answers to the three walkthrough questions. |
| `scripts/.gitkeep`, `loadtest/results/.gitkeep` | Keep the empty folders in git until real files arrive. |
| `backend/pyproject.toml`, `uv.lock`, `.python-version` | Python 3.12 project managed by uv; the lock file pins exact versions so Docker and CI install the same thing. |
| `backend/app/config.py` | Typed settings read from environment variables, with defaults for running on your machine. |
| `backend/app/db.py` | Creates the async SQLAlchemy engine (connection pool) and session factory; `Base` is the parent of all tables. |
| `backend/app/main.py` | App factory: lifespan opens Postgres + Redis once per process, adds the `X-Instance-Id` header, dev-only CORS, docs at `/api/docs`. |
| `backend/app/routers/health.py` | `GET /api/health` (contract: exactly `{"status":"ok"}`) and `GET /api/status` (instance, DB and Redis reachability). |
| `backend/app/worker/main.py` | Worker entry point; today a heartbeat log, later the single ball simulator. |
| `backend/alembic.ini`, `backend/alembic/` | Database migrations; `env.py` reads our DB URL and table metadata. |
| `backend/tests/unit/test_health.py` | Locks the health contract: status 200, exact body, instance header present. |
| `backend/Dockerfile`, `.dockerignore` | One image for API and worker: installs locked dependencies with uv, runs uvicorn behind a proxy. |
| `web/` (create-next-app) | Next.js + TypeScript + Tailwind app; ESLint for linting. |
| `web/next.config.ts` | Static export (`out/`) so Caddy can serve the site from the same origin as the API; trailing slashes for clean folder URLs. |
| `web/lib/api.ts` | The single place that knows the API base URL (empty in production = same origin). |
| `web/components/StatusBadge.tsx` | Calls `/api/health` and shows whether the API is up and which instance answered. |
| `web/app/page.tsx` | Landing page with the status badge and a link to the demo match. |
| `web/app/match/[id]/page.tsx` | Match centre placeholder; pre-renders only `demo` for the static export. |
| `docker-compose.yml` | The whole system on one machine: Postgres, Redis, two API instances (`api-1`, `api-2`), the worker and Caddy on `localhost:8080`. |
| `infra/caddy/Dockerfile` | Builds the Next.js export inside Docker, then copies it into a Caddy image. |
| `infra/caddy/Caddyfile` | Single origin: `/api/*` and `/ws` go round-robin to the two API instances (with health checks); everything else is the static site. |
| `.dockerignore` | Keeps secrets, `node_modules` and build output out of the Docker build. |
| `.github/workflows/ci.yml` | On every push: lints, migrates and tests the backend against real Postgres/Redis; lints, builds and type-checks the web app. |

## Day 1 — Tue 22 Dec: data model, auth, cricket engine, REST feed

| File | Why it exists |
|---|---|
| `backend/app/models.py` | All ten tables. Rules that must never break (one prediction per fan per over, unique ball sequence) are database constraints, so they hold even with two API instances. |
| `backend/alembic/versions/` | Versioned schema changes generated from the models; `alembic check` in CI fails if someone changes a model without a migration. |
| `docker-compose.yml` → `migrate` | Runs `alembic upgrade head` once at startup; the API and worker wait for it to finish. |
| `backend/app/security.py` | Argon2id password hashing (in a thread, so it never blocks other requests) and signed JWT login tokens. |
| `backend/app/deps.py` | Shared route dependencies: database session, Redis, `CurrentUser` (401) and `AdminUser` (403). |
| `backend/app/schemas.py` | Validates request bodies; unknown fields such as `role` are ignored. |
| `backend/app/errors.py` | One error shape for the whole API: `{"detail": {"code", "message"}}`. |
| `backend/app/services/ratelimit.py` | Sliding-window rate limiter in Redis, shared by both API instances. |
| `backend/app/routers/auth.py` | `POST /api/auth/signup`, `POST /api/auth/login`, `GET /api/auth/me`. |
| `backend/app/seed.py` | Creates the admin and demo fan logins at startup; safe to run again. |
| `backend/tests/contract/` | Tests that call a running server through `BASE_URL`, the way the graders do; the same tests run locally, in CI and against the live site. |
| `backend/app/cricket/rosters.json` | Two made-up teams of 11. No real players, so the AI can't mix in real-world stats. |
| `backend/app/cricket/model.py` | Plain data types: `Team`, `MatchSetup` and `Delivery` (one ball). |
| `backend/app/cricket/fold.py` | Turns the list of balls into the full scorecard. The only place cricket scoring rules live. |
| `backend/app/cricket/engine.py` | Decides the next ball from the current scorecard. Keeps no state, so the worker can carry on after a restart. |
| `backend/tests/unit/test_fold.py`, `test_engine.py` | Scoring rules against hand-worked examples, and checks that whole simulated matches follow the laws. |
| `backend/app/realtime/messages.py` | The JSON format of a ball, shared by the REST feed, the live WebSocket feed and the replay. |
| `backend/app/worker/lock.py` | Redis leader lock, so only one worker ever bowls. |
| `backend/app/worker/simulator.py` | Bowls on fixed deadlines, stores each ball, then publishes it. Continues the same match after a restart. |
| `backend/app/worker/main.py` | Worker entry point: takes the lock, runs the simulator, stops cleanly when Docker asks. |
| `backend/app/cricket/overs.py` | Which over is open for predictions right now. |
| `backend/app/services/matches.py` | Database reads for matches, balls and the scorecard. |
| `backend/app/routers/matches.py` | `GET /api/matches`, `/{id}`, `/{id}/balls?since=` and the admin-only `POST /{id}/simulate`, which sends a command to the worker. |
| `backend/tests/contract/test_feed.py` | Checks ball order, replay, pace and that the score is right, by adding up the raw balls independently. |

### How a ball is born
1. `Simulator.run()` wakes at the next deadline (every 2.5 s) or when an admin command arrives.
2. `next_delivery()` in `cricket/engine.py` decides what happens, from the current scorecard.
3. If it's the first ball of an over, `_lock_over()` closes predictions for that over.
4. The ball is saved with the next `seq` and the score after it. Steps 3 and 4 are one database transaction.
5. Only after the commit does `publish()` send it to the Redis channel `match:demo`.
6. Both API instances listen to that channel and pass the ball to their connected fans (Day 2).