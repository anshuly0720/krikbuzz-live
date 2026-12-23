# Architecture

_Grows as features land. Still to come: the Ask pipeline, and what breaks first at 100,000 fans._

## System

```mermaid
flowchart TB
    fan["Fan's browser"] -->|"one address for everything"| caddy["Caddy"]
    caddy -->|"/"| site["Next.js static site"]
    caddy -->|"/api and /ws"| api1["api-1 (FastAPI)"]
    caddy -->|"/api and /ws"| api2["api-2 (FastAPI)"]
    worker["worker: the ball simulator"] -->|"1. save the ball"| pg[("PostgreSQL")]
    worker -->|"2. publish the ball"| redis[("Redis")]
    redis -->|"every ball"| api1
    redis -->|"every ball"| api2
    api1 --> pg
    api2 --> pg
```

- **Caddy** is the only public entry point. It serves the site and shares API traffic between the two instances, skipping one that fails its health check.
- **api-1 and api-2** are identical and keep nothing important in memory. Shared state is in Postgres or Redis.
- **worker** is the only process that creates balls.
- **PostgreSQL** is the source of truth. **Redis** carries messages, rate limits and the simulator lock; losing it loses no match data.

## Rules the design depends on
1. **Save, then publish.** A ball is committed to Postgres before any fan can see it, so a replay from the database is always complete.
2. **One writer.** The worker holds a Redis lock while it bowls. If two workers ever tried, the primary key `(match_id, seq)` would reject the second ball.
3. **Balls are the only stored facts.** `fold()` calculates the score, run rate and figures from them, so the scoreboard, API and AI can't disagree.
4. **The database enforces what must never break**, such as one prediction per fan per over. A check in Python alone could be beaten by two requests at the same moment.

## The life of a ball

```mermaid
sequenceDiagram
    participant W as Worker
    participant P as PostgreSQL
    participant R as Redis
    participant A as api-1 and api-2
    participant F as Fans
    Note over W: every 2.5 s, on fixed deadlines
    W->>W: decide the next ball from the scorecard
    W->>P: begin, lock the over if this is its first ball
    W->>P: insert the ball with its seq and score, commit
    W->>R: publish to match:demo
    R->>A: deliver to both instances
    A->>F: send to every connected fan
```

If the worker crashes, Docker restarts it. It reads the current match back from Postgres and carries on with the next `seq`.

## How a reconnecting fan gets missed balls

Every ball has a number, `seq`, that only goes up. The browser remembers the last one it has. When the connection drops, it opens a new one and asks for everything after that number.

```mermaid
sequenceDiagram
    participant F as Fan
    participant A as api-1 or api-2
    participant P as PostgreSQL
    participant R as Redis
    Note over F: has ball 41, connection drops
    Note over F: waits a moment, longer after each failed try
    F->>A: /ws?matchId=demo&since=41
    A->>A: 1. add the fan to the live queue
    A->>P: 2. read the balls after 41
    R->>A: ball 44 arrives meanwhile, waits in the queue
    P->>A: balls 42, 43 and 44
    A->>F: 42, 43, 44, then "hello"
    A->>A: 3. drop 44 from the queue, it was already sent
    A->>F: 45, 46, ... live
```

**Why nothing is lost:** the order of steps 1 and 2. A ball is saved before it is published, and the fan joins the queue before we read the database. So a ball that is bowled during the reconnect is in the database, in the queue, or in both, but never in neither. The copy is dropped by its `seq`.

**When Redis loses a message** (it doesn't keep any), the API sees the hole in the numbers: 44 is followed by 46. It then reads the missing balls from Postgres before it sends anything newer. It also checks after 5 quiet seconds and after every new connection to Redis.

**Other things that can go wrong:**

| Problem | What happens |
|---|---|
| A fan's phone is too slow | After 256 waiting messages we disconnect it (code 4408), so it can't use up our memory. It reconnects and gets what it missed |
| The connection is dead, but nobody noticed | The server sends something at least every 5 seconds. After 12 quiet seconds the browser reconnects |
| The network blocks WebSockets | After three failed tries, the page asks for new balls with normal requests and says that it updates every few seconds |
| Thousands of fans reconnect at once | Each waits a random time, up to 10 seconds, so they don't all arrive together |

### Messages on the WebSocket

| `type` | When | Content |
|---|---|---|
| `ball` | every ball | the ball and the score after it; the only type with a `seq` |
| `hello` | once, after the replay | `lastSeq`, `instance`, `viewers` |
| `snapshot` | once, for a fan who connects without `since` | the full scorecard |
| `viewers` | every 5 seconds | how many fans are watching |
| `over_complete` | an over ends | `loop`, `innings`, `over`, `runs`, `bucket` |
| `leaderboard` | after an over that somebody predicted | the best 10 |
| `chat` | a fan writes | the message |
| `loop_start`, `match_end` | a new match begins, a match ends | `loop`, and the `result` |

## Predictions: closing an over, then scoring it

A fan may predict an over until its first ball. The risk is a prediction that arrives in the same moment as that ball: the fan could already know the result. Checking the time or the score first and saving afterwards leaves a gap, so we use a row lock in Postgres.

```mermaid
sequenceDiagram
    participant F as Fan
    participant A as api-1 or api-2
    participant P as PostgreSQL
    participant W as Worker
    participant R as Redis
    F->>A: over 8, "6-10"
    A->>P: read the row of over 8, FOR SHARE
    P->>A: open
    W->>P: first ball of over 8: set the row to locked
    Note over P,W: has to wait for the fan's transaction
    A->>P: save the prediction, commit
    P->>W: now locked, the ball is saved in the same transaction
    Note over F,W: whoever asks from now on gets 409 over_locked
    W->>W: the sixth legal ball ends the over
    W->>P: in one transaction: over scored, 10, 3 or 0 points for everyone
    W->>R: publish over_complete and leaderboard
    R->>A: deliver to both instances
    A->>F: new points and places
```

- **Many fans at once don't block each other.** `FOR SHARE` locks can be held together. Only the worker's update excludes them.
- **One prediction per fan per over** is a unique constraint. If the same fan asks both instances at the same moment, the database refuses the second one.
- **Scoring can be repeated safely.** It has its own transaction and only touches overs that are not scored yet. If the worker crashes or the database is away, it scores the over before the next ball.
- **Scoring never stops the match.** The ball is saved first. If scoring fails, balls keep coming.
- **The leaderboard is calculated in Postgres** after each over and copied to Redis. Reading it costs one Redis request, however many fans look.

## Chat: from the text field to every fan
1. **Login**, then **length** (1 to 280 characters).
2. **Rate limit** in Redis: 5 messages in 10 seconds, counted for both instances together. It comes before moderation, so a slow check can't stretch the 10 seconds.
3. **Moderation.** The word filter has English, Hindi and Hinglish abuse and threats. It also finds spellings such as `f u c k`, `f**k` and `sh1t`. An AI check for what a word list can't see comes next.
4. **Save, then publish**, like the balls. Whoever misses a message finds it in the history after reconnecting.

Blocked messages go to `moderation_log` with the reason, and nobody else sees them.

## Data model

```mermaid
erDiagram
    users ||--o{ predictions : makes
    users ||--o{ chat_messages : writes
    users ||--o{ moderation_log : "is blocked in"
    users |o--o{ push_subscriptions : owns
    matches ||--o{ balls : has
    matches ||--o{ overs : has
    matches ||--o{ chat_messages : has
    matches ||--o{ innings_summaries : has
    matches ||--o{ moderation_log : has
    matches ||--o{ push_subscriptions : has
    overs ||--o{ predictions : "is predicted in"

    users {
        int id PK
        text email UK
        text password_hash "Argon2id"
        text role "fan or admin"
    }
    matches {
        text id PK "demo"
        int loop "which replay of the match"
        int overs_per_innings
        text batting_first
    }
    balls {
        text match_id PK
        bigint seq PK "never repeats"
        int loop
        int innings
        int over "from 0"
        int runs
        jsonb wicket
        jsonb score "after this ball"
        text commentary
    }
    overs {
        text match_id PK
        int loop PK
        int innings PK
        int over PK
        text status "open, locked, scored, void"
    }
    predictions {
        int id PK
        int user_id FK "unique with the over"
        text bucket "0-5, 6-10, 11+"
        int points
    }
```

`llm_calls` (not drawn) records every AI request with its speed and outcome.

## Trade-offs so far

| Choice | Why | What it costs |
|---|---|---|
| Postgres, not MongoDB | Unique constraints and row locks give safe predictions and gap-free balls | The schema needs migrations |
| Redis pub/sub, not Streams | Very simple and fast | A message sent while an instance is disconnected is lost, so replays always read Postgres |
| Static site, not server rendering | No Node server to run, and one address for site, API and WebSocket | Pages load their data in the browser |
| Load the user on every request | A role change applies at once | One extra indexed query per request |
| Keep only the current match | `since=0` stays fast, even for 50 clients at once | No history of old matches |
| The browser works out the scorecard from the balls | No extra request after each ball, and it works offline | The scoring rules exist in Python and in TypeScript. Tests compare the two on the same matches |
| Login token in `localStorage` | The API contract asks for a Bearer token | A script injected into our page could read it. We show all text through React, which escapes it, and the site loads no scripts from elsewhere. The one exception is the API docs page, whose viewer comes from a CDN |
| The word filter works on words, not on meaning | Instant, free, and works when the AI is down | It misses polite-sounding insults. The AI check will cover those |
| One small server | Cheap and simple | At 500 fans it gets short of CPU while many of them connect at once (see the load test in the README) |
