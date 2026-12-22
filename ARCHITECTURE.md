# Architecture

_Grows as features land. Still to come: reconnect replay, prediction scoring, the Ask pipeline, and what breaks first at 100,000 fans._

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
    A->>F: send to connected fans (Day 2)
```

If the worker crashes, Docker restarts it. It reads the current match back from Postgres and carries on with the next `seq`.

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