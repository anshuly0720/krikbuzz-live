# Krikbuzz Live

A real-time cricket match centre: live scoreboard, ball-by-ball feed, AI commentary, over predictions with a leaderboard, fan chat and "Ask the match".

A simulator plays an endless T20 between two made-up teams, so the match with id `demo` is always live. Built 21–25 Dec 2026 with Next.js, FastAPI, PostgreSQL, Redis and WebSockets.

<p>
  <img src="docs/screenshots/phone.png" width="230" alt="The live match on a phone: score, batters, bowler, this over's balls and the ball-by-ball feed">
  <img src="docs/screenshots/balls.png" width="230" alt="The ball-by-ball feed with commentary: two fours, a wide and singles">
  <img src="docs/screenshots/ask.png" width="230" alt="Ask the match: two answers from the scorecard, and a refusal to predict the winner">
</p>
<p>
  <img src="docs/screenshots/desktop.png" width="720" alt="The live match on a desktop: the scoreboard on the left, the feed on the right">
</p>

## Live link
**https://krikbuzz-live.duckdns.org**

API docs: https://krikbuzz-live.duckdns.org/api/docs

## Test logins
These are created automatically at startup:

| Role | Email | Password (live site) | Password (local setup) |
|---|---|---|---|
| Admin | `admin@example.com` | `krik-admin-2026` | `change-me` |
| Fan | `fan@example.com` | `krik-fan-2026` | `change-me` |

The admin gets one more page, [/admin/](https://krikbuzz-live.duckdns.org/admin/). It can bowl a wicket or a six on demand, change the speed, pause the match, and it shows how the system is doing.

## Quick start (local)
1. Copy the settings file: `cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`)
2. `docker compose up -d --build`
3. Open http://localhost:8080. API docs: http://localhost:8080/api/docs

The AI needs two keys in `.env`, both free and without a payment method: `GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com) and `GROQ_API_KEY` from [Groq](https://console.groq.com). Without them everything still works: commentary and summaries use prepared texts, Ask answers the common questions from the scorecard, and the chat relies on the word filter.

## Deploying
You need a Linux server with Docker, ports 80 and 443 open, and a domain that points to it.

```bash
git clone https://github.com/anshuly0720/krikbuzz-live.git
cd krikbuzz-live
bash scripts/init-env.sh your-name.duckdns.org   # once: creates .env with random secrets
bash scripts/set-key.sh GEMINI_API_KEY           # once, for the AI (then the same with GROQ_API_KEY)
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
| M5 | Fan chat | ✅ |
| M6 | AI commentary and Ask the match | ✅ |
| M7 | Product quality | ✅ Phone first, dark mode, usable with only a keyboard, labels for screen readers, a message for every error |
| G1 | Two WebSocket instances with Redis | ✅ |
| G2 | AI innings summary | ✅ |
| Bonus | Voice Ask | ✅ |
| Bonus | Offline scorecard | ✅ |
| Bonus | Wicket alerts | ✅ |

**How to try the bonus features**
- **Voice Ask:** open the Ask tab and tap the microphone. The answer is read aloud. Works in Chrome, Edge and Safari. A browser without speech recognition doesn't show the microphone.
- **Offline scorecard:** open the match, switch the connection off and reload. The last scorecard is still there, with the time of its last ball, and it goes live again by itself.
- **Wicket alerts:** turn them on in the Balls tab. They arrive even when the tab is closed, at most one a minute, and stop after an hour, because this match never ends. On an iPhone, first add the site to the Home Screen and open it from there.

## Tests
Run these from `backend/`:

```bash
uv run pytest                  # unit tests: scoring rules, simulator, replay, points, word filter, AI checks
uv run pytest tests/contract   # contract tests against the running stack (localhost:8080)
uv run python -m scripts.eval_ai     # 34 questions and 12 chat messages for the real AI
uv run python -m scripts.llm_check   # which AI model is fast and good enough for which job
uv run python -m app.clean_tests     # deletes the accounts that the contract tests made
```

The website has its own tests, run from `web/`:

```bash
npm test                       # scorecard, reconnecting, predictions, offline copy and wording
```

The website works out the scorecard from the balls by itself. Its tests compare that with scorecards made by the Python rules (`backend/scripts/web_fixture.py`), so the two can't drift apart.

To run the contract tests against another server, set `BASE_URL` and `ADMIN_PASSWORD`. CI runs both sets on every push. Results on 25 Dec 2026: 554 unit tests, 82 contract tests and 51 website tests passed.

## Load test
50 fans watch the live site for two minutes. Halfway, 10 of them drop out for 6 seconds and come back asking for what they missed. Measured from the ball's timestamp on the server until the fan has it:

| Where the fans were | Day | Typical delay | 95% of balls within | Slowest | Missing, doubled or out of order |
|---|---|---|---|---|---|
| A laptop at home in India | 25 Dec 2026 | 35 ms | 102 ms | 116 ms | 0 |
| The same laptop | 22 Dec 2026 | 37 ms | 48 ms | 338 ms | 0 |
| On the server itself | 22 Dec 2026 | 16 ms | 21 ms | 29 ms | 0 |

**500 fans**, arriving within 10 seconds (run on the server itself): again nobody missed a ball, but 95% of the balls took up to 1.2 seconds. The small server (2 shared CPU cores, which the test was using too) gets busy while many fans connect at once.

The first runs from the laptop were slower, with one or two balls about 2 seconds late for everyone. The laptop was short of memory, and in a later report we could see the test script itself freeze, so that is the likely cause.

A weak internet line shows as well. On the evening of 25 Dec, with 50 fans in a browser on the same laptop, 98% of the balls arrived within a second and the rest up to a few seconds late. None went missing. It was always the same few connections, on both API instances, so the line is the likely cause.

All reports are in [loadtest/results](loadtest/results). To run it yourself, from `backend/`:

```bash
uv run python ../loadtest/ws_fanout.py --url https://krikbuzz-live.duckdns.org --clients 50
```

**Breaking it on purpose:** `loadtest/chaos.py` kills or freezes one part of a local copy after the other, while 50 fans watch and 20 others guess every over: both API instances, the worker, Redis, Postgres, the web server, and finally everything at once. On 25 Dec 2026, after 11 such disasters and 252 reconnects, all 50 fans had every ball once and in order. No confirmed guess was lost, and all 280 scored guesses had the right points.

`loadtest/cost_per_fan.py` measures the server instead: how much processor time and memory one more fan costs. [What breaks first at 100,000 fans](ARCHITECTURE.md#what-breaks-first-at-100000-fans) uses both.

## Speed and accessibility
Google's [PageSpeed Insights](https://pagespeed.web.dev/) for the live site, on 25 Dec 2026:

| Page | Performance | Accessibility | Best practices | SEO |
|---|---|---|---|---|
| Home, phone | 100 | 100 | 100 | 100 |
| Match, phone | 96 | 100 | 100 | 100 |
| Match, desktop | 98 | 100 | 100 | 100 |

Such tools find only a part of the problems. So we also used every page with nothing but a keyboard, and checked it from 320 to 1280 pixels wide, in light and in dark mode. Animations stop when the device asks for less motion.

## How good is the AI?
`scripts/eval_ai.py` asks 34 questions and works out the right answers from the scorecard. It also sends 12 chat messages, half of them abusive.

| Run with the real AI | Questions | Messages |
|---|---|---|
| 24 Dec 2026, first | 31 of 34 | 12 of 12 |
| 24 Dec 2026, after fixing what it showed | 33 of 34 | 12 of 12 |
| 25 Dec 2026, with a second try for Ask | 34 of 34 | 9 of 12 |
| 25 Dec 2026, only the messages, after fixing the chat check | | 12 of 12 |

What each run showed us:
- **First:** two right answers were refused because our check was too strict, and one question about yesterday got today's number.
- **Second:** a right answer was refused because the AI hadn't shown its calculation. Since then it is told what was missing and gets a second try.
- **Third:** three rude messages got into the chat, because one slow AI answer had switched the chat check off for half a minute. Now the next model is asked as well when one is slow. A unit test replays that run.

**In none of the runs did an invented number get through.**

How the AI is kept from inventing numbers is in [ARCHITECTURE.md](ARCHITECTURE.md#ask-the-match-an-answer-or-a-refusal-never-a-guess).

## Known limitations
- **The AI is limited by the free plans.** Many balls get a prepared line instead of a live one (`commentarySource` in the API says which). And after about 240 chat messages in a day, only the word filter checks the chat.
- **Ask sometimes refuses a question it could answer.** We prefer that to a wrong number.
- **One small server.** If it goes down, the site is down until it is back. Docker restarts everything after a crash or a reboot.
- **Voice Ask sends the recording to the browser's own speech service** (Google for Chrome, Apple for Safari). Our server only gets the text.
- **No password reset**, because the site doesn't send emails.
- **The leaderboard has no seasons.** Points add up from the first match on.

## API decisions
Where the brief left something open, this is what we chose:

- **Overs count from 0.** The first over is `over: 0`, and its balls show as 0.1 to 0.6. Balls and predictions use the same numbering.
- **`ball` is the number of legal balls bowled in the over so far**, so a wide or no-ball repeats the previous number.
- **`seq` never goes back**, not even when a new match starts.
- **Only the current match is kept.** The previous match's balls are deleted 60 seconds after a new one starts, so `since=0` always returns a small, fast reply (about 260 balls at most).
- **A negative or empty `since` means 0.** Anything else that isn't a whole number returns 422.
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
- **`POST /ask`** needs no login and allows 30 questions a minute. Besides `answer` it returns `source` (`scorecard`: built by code, `ai`: written by AI and checked, `none`) and `refused`.
- **Ask only knows the current match.** Predictions, opinions and questions about other days or matches are refused.
- **`commentary` in a ball can be `null` for some seconds.** Then the AI is still writing. The line follows as a `commentary` message with the ball's `ballSeq`, and is stored with the ball. If the AI is too slow, a prepared line takes its place.
- **`commentarySource`** is `ai` for a line written live, and `prepared` for one from our collection. An AI wrote that collection too, during development, and the names and the shot come from the ball.
- **The AI only works while somebody is watching.** The match never stops, and the free plans have daily limits.
- **`GET /api/matches/{id}/summaries`** returns the last three finished innings, newest first. The WebSocket sends new ones as `innings_summary`.
- **`GET /api/push/key`, `POST` and `DELETE /api/push/subscribe`** turn wicket alerts on and off, without a login. We only accept the addresses of the real push services (Google, Mozilla, Apple, Microsoft), because our server sends requests to them.
- **`GET /api/status`** is for uptime monitors. It contains `"live":true` as long as balls are arriving, while `/api/health` only says that the API is up. Both answer `HEAD` requests too.
- **`GET /api/admin/overview`** is for admins only: AI requests of the last 24 hours and the number of browsers with alerts.
- **After a run-out, the new batter takes the end of the player who is out.** This is a small simplification of the real rule.

## Docs
- [ARCHITECTURE.md](ARCHITECTURE.md): diagrams, data model, trade-offs
- [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md): short answers to the three walkthrough questions
- [docs/DEVLOG.md](docs/DEVLOG.md): what was built each day and why

All dates are in Indian time (UTC+5:30). The commits of 24 Dec were made at 3:26 in the morning, so in some other time zones GitHub lists them under 23 Dec.

## AI usage log
I built Krikbuzz Live with Claude, an AI assistant, as my coding companion. It worked like pair programming: I decided what we build and under which rules, and I tested every step before it went live. Claude wrote the code, the tests and the docs, one small step at a time.

**My decisions**
- **The stack:** Next.js, FastAPI and PostgreSQL, with WebSockets and Redis Pub/Sub for the live feed.
- **The scope:** every required feature, both good-to-have features and all three bonus features.
- **Nothing that costs money.** So the AI has to fit into free daily limits. That is why code answers the common questions, and why many balls get a prepared line.
- **My own server** on Google Cloud. I set it up with the domain and the keys, and I deploy every update myself.
- **The way of working:** small steps. I applied each one myself and ran its tests before I committed it. After each day, everything built so far was checked against the brief again.

**My testing**

| Day | What we built | How I tested it |
|---|---|---|
| 21 Dec | Skeleton of the API and the website | Ran both on my laptop |
| 22 Dec | Docker setup, CI, login, scoring rules, simulator, live feed, first deploy | 33 contract tests on the live site, load tests with 50 and 500 fans, and my phone on mobile data |
| 23 Dec | Predictions, leaderboard, chat | 56 contract tests on the live site, and on my phone a real guess with its points |
| 24 Dec | AI commentary, Ask the match, summaries, chat check | Timed the free AI models the day before, ran the evaluation with the real AI twice, 71 contract tests on the live site |
| 25 Dec | Voice Ask, offline scorecard, wicket alerts, admin page, final audit | Each one by hand on my laptop, the alerts on my iPhone too, the evaluation again, 81 contract tests and the load test on the live site, and a restart of the server |

**What went wrong, and how it came out**
- **The first plan had live AI commentary for every ball.** When I timed the free models, one was overloaded and another allowed only 100 requests a day. Now each job uses the model that fits, and prepared lines fill the gaps.
- **Our check of AI answers was too strict.** My first evaluation with the real AI showed it: two right answers were refused. The unit tests use a pretend AI and hadn't noticed.
- **One slow AI answer switched the chat check off.** In my third evaluation three rude messages got through. A slow model was paused like a broken one, and soon all three models were paused. Now the next model is asked as well when one is slow.
- **I pressed "Wicket" nine times and got no alert.** Alerts are limited to one a minute, but the page didn't say so. Now it does.
- **A key was pasted twice on the server, and nothing complained.** The site quietly used prepared lines, until we checked it after the deploy. Now the script tests every key before it saves it.
- **Nonsense from an AI could end in an error page.** Before the submission I asked Claude to break the app on purpose. An AI answer in an unexpected shape, such as a list instead of a word, would have reached the fan as an error. Now it counts as no answer, and the next model or the fallback takes over.
- **The first offline version got stuck on "Loading".** It had lost two files. Claude's test in a real browser caught that before the step reached me.

**AI inside the product.** Ask, innings summaries, live commentary and the second chat check use open models on Groq and Google's Gemini and Gemma, all on free plans. Claude wrote the prepared commentary lines.
