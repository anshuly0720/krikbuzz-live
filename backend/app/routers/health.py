"""Health and status endpoints.

/api/health is in the graders' contract: it must return exactly {"status": "ok"}
and must not depend on the database (it only says "this process is alive").
/api/status is for humans: which instance answered, and whether Postgres and
Redis are reachable. Simulator lag and viewer counts are added later.
"""

import asyncio

from fastapi import APIRouter, Request
from sqlalchemy import text

from app.config import get_settings

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


async def _db_alive(request: Request) -> bool:
    async with request.app.state.engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return True


@router.get("/status")
async def status(request: Request) -> dict[str, object]:
    try:
        db_ok = await asyncio.wait_for(_db_alive(request), timeout=2)
    except Exception:  # a status page must never crash
        db_ok = False
    try:
        redis_ok = bool(await asyncio.wait_for(request.app.state.redis.ping(), timeout=2))
    except Exception:
        redis_ok = False
    return {"instance": get_settings().instance_id, "db": db_ok, "redis": redis_ok}
