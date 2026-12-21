# Architecture

_Work in progress. Will cover: system diagram, data model, ball lifecycle, reconnect replay, prediction locking, the Ask pipeline, trade-offs, and what breaks first at 100,000 fans._

## Components
- **Caddy**: the single entry point. Serves the web app at `/` and load-balances `/api/*` and `/ws` across two API instances.
- **api-1, api-2**: FastAPI (REST + WebSocket hub). Stateless; shared state lives in Redis/Postgres.
- **worker**: the only process that runs the ball simulator.
- **PostgreSQL**: source of truth. **Redis**: pub/sub bus, rate limits, caches.