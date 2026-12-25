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
| `web/components/StatusBadge.tsx` | Calls `/api/health` and shows whether the API is up and which instance answered. (Day 2 replaced it with the real match screen.) |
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
6. Both API instances listen to that channel and pass the ball to their connected fans.

## Day 2 — Tue 22 Dec (evening): live feed, first deploy, match screen

Day 1 was done by 17:47, so Day 2 started the same evening instead of on 23 Dec.

| File | Why it exists |
|---|---|
| `docker-compose.prod.yml` | What is different on the live server: closed database ports, HTTPS, memory limits, limited logs. |
| `infra/caddy/Caddyfile` | Now also gets the HTTPS certificate, tries the other API while one restarts, and sets security and cache headers. |
| `scripts/init-env.sh` | Creates the server's `.env` with random secrets. The two test logins in it are public on purpose. |
| `scripts/deploy.sh` | Gets the new code, builds, migrates, restarts one API at a time, and succeeds only if fresh balls arrive. |
| `backend/app/realtime/hub.py` | One Redis subscription per API instance; passes each message to all its fans and fills holes from Postgres. |
| `backend/app/realtime/connection.py` | One fan's WebSocket: first the missed balls, then live ones. Disconnects a fan who is too slow. |
| `backend/app/realtime/viewers.py` | Counts the fans on both instances together. |
| `backend/app/routers/live.py` | `WS /ws`: checks the request and prepares the replay or the first scorecard. |
| `backend/tests/unit/test_hub.py` | The replay promise under 200 random timings, with a third of the Redis messages lost. |
| `backend/tests/contract/test_live.py` | The WebSocket contract against a running server, including a reconnect. |
| `loadtest/ws_fanout.py` | 50 or more fans at once: delays, lost balls, and whether the network or our server was slow. |
| `backend/scripts/web_fixture.py` | Exports simulated matches, so the website's scorecard is tested against the Python rules. |
| `web/lib/connection.ts` | Keeps the WebSocket open: retries, notices silence, asks for missed balls. |
| `web/lib/live.ts` | How each message changes what the screen knows. |
| `web/lib/scorecard.ts` | The scorecard worked out from the balls, the TypeScript twin of `fold.py`. |
| `web/lib/describe.ts`, `session.ts`, `types.ts` | Balls in words, who is logged in, and the shape of the API's JSON. |
| `web/hooks/useLiveMatch.ts` | Connects the files above to React. |
| `web/components/` | The scoreboard, ball feed, scorecard, tabs, and the login and signup form. |

### How a reconnecting fan gets missed balls
1. `LiveConnection.retry()` in `web/lib/connection.ts` waits a moment, then `connect()` opens `/ws?since=<last seq>`.
2. `live()` in `backend/app/routers/live.py` checks the request and picks `replay()`, because `since` is given.
3. `Connection.serve()` in `realtime/connection.py` first adds the fan to the live queue (`room.listeners.add`), and only then reads the missed balls from Postgres.
4. `Connection._send()` sends the missed balls and `hello`, then the queue. `Cursor.accept()` skips balls that were already sent.
5. The browser collects the missed balls until `hello` and shows them in one go. `addBalls()` in `web/lib/live.ts` ignores any ball it already has.

### What we learned
- **The first slow load test was probably the laptop, not the server.** Windows had run out of memory, and in a later run we could see the test script itself freeze. Timing a plain request next to the balls made that visible.
- **With 500 fans the small server is the limit too.** While many of them connect at once, balls arrive up to 1.5 seconds late, although none is lost.
- **Some networks block WebSockets.** One browser we tested with never got a connection through, so the page now falls back to normal requests.

## Day 3 — Wed 23 Dec: predictions, leaderboard, chat

| File | Why it exists |
|---|---|
| `backend/app/cricket/overs.py` | Now also knows the ranges, the points, and which overs are finished. |
| `backend/app/services/predictions.py` | Scores finished overs, voids the ones that are never bowled, and calculates the leaderboard. |
| `backend/app/routers/predictions.py` | `POST` and `GET /predictions`, `GET /leaderboard`. |
| `backend/app/worker/simulator.py` | Scores an over right after its last ball, in a transaction of its own. |
| `backend/app/moderation/` | The word filter: `blocklist.txt` (words), `local.py` (finds them in disguise), `moderator.py` (runs one check after another, so the AI check can join). |
| `backend/app/routers/chat.py` | `POST` and `GET /chat`: length, rate limit, moderation, save, publish. |
| `backend/tests/unit/test_overs.py`, `test_moderation.py` | The edges of the ranges, the points, and what the filter must block and must let through. |
| `backend/tests/contract/test_predictions.py`, `test_chat.py` | Both features against a running server: two requests at once, a real over from guess to points, and a message that reaches a fan on the other instance. |
| `web/lib/predictions.ts` | Which over is open and how many balls are left, the TypeScript twin of `overs.py`. |
| `web/hooks/usePredictions.ts` | Your own guesses and place, loaded again after every over. |
| `web/hooks/useHashTab.ts` | Keeps the open tab in the address (`#chat`), so a reload or a login comes back to it. |
| `web/components/PredictPanel.tsx`, `LeaderboardPanel.tsx`, `ChatPanel.tsx`, `LoginPrompt.tsx` | The three new tabs, and what they show without a login. |

### How a guess becomes points
1. `predict()` in `routers/predictions.py` reads the over's row with `FOR SHARE`, checks that it is `open`, and saves the guess.
2. When the over starts, `_lock_over()` in `worker/simulator.py` sets the row to `locked`, in the transaction that saves the first ball. It has to wait for guesses that are being saved, and later ones see `locked`.
3. After the last ball, `_settle()` calls `settle_overs()`: the over becomes `scored`, and one `UPDATE` gives everyone 10, 3 or 0 points.
4. `refresh_leaderboard()` calculates the ranking in Postgres and copies it to Redis.
5. The worker publishes `over_complete` and `leaderboard`. The browser updates the list, and asks for your own points after a short random wait, so not everyone asks at once.

### What we learned
- **A lock has to be tested against the clock.** 12,554 guesses fired around the start of overs: none was accepted after the first ball.
- **Kill the worker on purpose.** After six kills and three restarted matches, every guess had its points or was void, and no points were wrong.
- **A word filter needs tests in both directions.** Ours missed `f**k` at first, and blocked "you are right, stupid shot".
- **A correct refusal can look like a bug.** A tap just after the first ball was refused, but the page had already moved on to the next over and lost the message. Now "Too late" stays visible while that over is bowled.

## Day 4 — Thu 24 Dec: the AI features

| File | Why it exists |
|---|---|
| `backend/app/ai/catalog.py` | Which AI models we use, their free limits, and which job gets which share. |
| `backend/app/ai/llm.py`, `setup.py` | Ask one model after another until one answers. Counts requests, gives failing models a break, logs every request. |
| `backend/app/ai/direct.py` | Answers common questions from the scorecard, without any AI. |
| `backend/app/ai/facts.py` | The scorecard as a short text: everything the AI may know. |
| `backend/app/ai/grounding.py` | Compares every number and name in an AI text with the facts. |
| `backend/app/ai/ask.py`, `backend/app/routers/ask.py` | "Ask the match" from the question to the answer or refusal, and the API for it. |
| `backend/app/ai/commentary.py`, `lines.json` | What the AI is told about a ball, the check of its line, and the prepared lines. |
| `backend/app/ai/summary.py` | The innings summary: built by code first, then a checked AI version. |
| `backend/app/moderation/ai.py` | The AI's look at a chat message, after the word filter. |
| `backend/app/worker/writers.py` | Writes commentary and summaries next to the simulator, without ever slowing it down. |
| `backend/app/ai/fake.py` | Stands in for the AI in tests and CI. |
| `backend/scripts/llm_check.py`, `eval_ai.py` | Which model fits which job, and how good the whole thing is with the real AI. |
| `scripts/set-key.sh` | Puts an AI key on the server without showing it on the screen. |
| `web/components/AskPanel.tsx`, `SummaryCard.tsx` | The Ask tab and the summary of the last innings. |

### How a question becomes an answer
1. `ask_the_match()` in `routers/ask.py` checks the length and the rate limit, and loads the balls of this match.
2. `ask()` in `ai/ask.py` refuses predictions and other days, then tries `answer_directly()`.
3. If no rule knows the question, `match_facts()` collects the facts, and `Llm.ask()` walks through the models until one answers.
4. `check()` puts the answer through `Grounding.problems()`. An empty list means that every number and name is in the facts.
5. The browser shows where the answer comes from: read from the scorecard, or written by AI and checked.

### What we learned
- **Measure before you plan.** We wanted AI commentary for every ball. Then a test showed that the generous free model was overloaded and the fast one allowed 100 requests a day. Now each job gets the model that fits, and prepared lines fill the gaps.
- **A check can be too strict.** With the real AI, two right answers were refused: one repeated "at least 5 balls" from the question, and one began with a Hindi word that looked like a name. Both are tests now.
- **An AI doesn't notice what you'd expect.** Asked how many runs someone scored yesterday, it gave today's number. Code refuses such questions before the AI sees them.
- **"Too many requests" is not a failure.** We first gave a busy model a longer and longer break, although it had told us to come back in a few seconds.

## Day 5 — Fri 25 Dec: bonus features, polish and docs

| File | Why it exists |
|---|---|
| `web/hooks/useVoice.ts` | Speaking a question and hearing the answer. |
| `web/public/sw.js`, `web/components/ServiceWorker.tsx` | Keeps the pages for offline use, and shows the alerts. |
| `web/lib/saved.ts`, `web/hooks/useSaving.ts` | The copy of the last scorecard in the browser. |
| `web/app/manifest.ts`, `web/public/*.png` | Name and icons, so a phone can add the site to its Home Screen. |
| `backend/app/push/keys.py` | Calculates the key pair for alerts from `JWT_SECRET`. |
| `backend/app/push/sender.py` | Sends an alert after a wicket, and forgets browsers that are gone. |
| `backend/app/routers/push.py`, `web/lib/alerts.ts`, `web/components/WicketAlerts.tsx` | Turning alerts on and off. |
| `backend/app/routers/admin.py`, `web/components/AdminPanel.tsx` | The admin page: simulator controls and how the system is doing. |
| `backend/app/clean_tests.py` | Deletes the accounts that the contract tests made on the live site. |
| `loadtest/cost_per_fan.py` | How much processor time and memory one more fan costs. |

### How a wicket becomes an alert
1. The switch in the Balls tab asks for permission and subscribes the browser at its push service. `POST /api/push/subscribe` saves the address.
2. When a ball with a wicket is saved and published, `simulator.py` calls `alerts.wicket()`. That only puts it into a queue.
3. `WicketAlerts.run()` picks it up, finds the browsers that got nothing in the last minute, and notes the time before it sends.
4. The push service wakes the service worker in the browser, which shows the notification.

### What we changed after testing
- **Ask** gets a second try when its answer fails the check, and code now answers two more of our suggested questions by itself. Before, they needed the AI and would have failed on a day with many visitors.
- **The page no longer jumps while loading.** The innings summary used to arrive after the balls and push them down.
- **The keyboard keeps its place** after a guess. The focused button was switched off, so the next Tab started at the top of the page.
- **`set-key.sh`** notices a key that was pasted twice, and tests a key before saving it.
- **The chat check no longer switches itself off.** When an AI model is slow, the next one is asked as well, and the first answer counts. In a simulation with 15% slow answers, more than half of the rude messages used to get through. Now it is none.
- **Commentary for byes** now fits their number. The live site said "they sneak a bye" for a ball that had run to the boundary.
- **Uptime monitors work.** Many send `HEAD` requests. We answered those with "405 not allowed", which can look like a site that is down. And `/api/status` now says if the match is live.

### What we learned
- **Test offline in a real browser.** The first version tidied up after one page while the next was still being kept, and deleted its files. No unit test would have shown it.
- **A limit that nobody mentions looks like a bug.** Nine wickets in a minute gave no alert, because of the limit of one a minute. Now the switch and the admin page say so.
- **Slow is not the same as broken.** We paused a slow model like a failing one. In the evaluation one slow answer led to the next, until all three models were paused and three rude messages got through.
- **Arriving is the expensive part.** A fan who connects costs as much processor time as 50 balls for a fan who is already there.
- **Automatic scores are the start, not the end.** The page had 100 points for accessibility while the keyboard still lost its place.

## Day 6 — Fri 25 Dec (evening): final audit

### What we checked
- **The contract, a second time.** A new script, written only from the brief and without a look at our own tests, went through every endpoint, a reconnect and 50 fans at once. It found one problem, the first one below.
- **A restart of the whole server**, first in a copy, then the real one. Both times the site came back by itself, and the match went on with the next ball.
- **Secrets:** every version of every file since the first commit. Nothing found.
- **Libraries:** `npm audit` and `pip-audit` know no security problems in them.
- **Ask:** about 60 new questions. Every answer that came from code was right.
- **The live site from a browser:** every endpoint that needs no login, a reconnect, and 50 fans at once. No ball was missing. Over a weak line 2% of them took more than a second (see the README).
- **The scorecard:** a second scorer, written from the laws of cricket and not from our code, agreed with ours on 1,000 simulated matches (135,136 balls). The website's own scorecard equalled the server's in 200 more.
- **Breaking it on purpose:** more than 700 hostile requests (strange input, forged tokens, floods), 11 disasters while 50 fans were watching (`loadtest/chaos.py`), 236 cases of nonsense from an AI, scripts in names and messages, and damaged data in the browser. No ball, guess or point was lost or wrong. The weak spots it found are below.

### What it changed
- **`/balls?since=` with nothing behind it** returns all balls. We answered with an error, although the WebSocket accepted the same thing.
- **An unknown address** shows a page of our own (`web/app/not-found.tsx`) with a way to the match.
- **The admin page** no longer offers a signup, because a new account is never an admin.
- **Nonsense from an AI counts as no answer.** A list where we expected a word used to end in an error for the fan.
- **Who won is never left to the AI.** On the live site, the AI's summary of a match left it out ("finished their innings at 195/9"), and our check wouldn't even have noticed the wrong winner. Now the headline after a match stays ours, and the AI may not write about winning.
- **`GET /balls` works without Redis.** It only failed because it also counts viewers there.
- **Unexpected errors** have the same JSON format as all others, and tell no details.
- **A damaged login in the browser** counts as logged out. It used to crash every page. And if a page ever crashes, `web/app/error.tsx` says so and offers to load it again.
