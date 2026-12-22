"""Health and status endpoints.

/api/health is in the graders' contract: it must return exactly {"status": "ok"}
and must not depend on the database (it only says "this process is alive").
/api/status is for humans: which instance answered, whether Postgres and Redis
are reachable, and how old the latest ball is (over 3000 ms means trouble).
"""

import asyncio
import time

from fastapi import APIRouter, Request

from app.config import get_settings
from app.services.matches import latest_ball

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


async def _last_ball_age_ms(request: Request) -> int | None:
    async with request.app.state.sessionmaker() as session:
        ball = await latest_ball(session, "demo")
    return int((time.time() - ball.created_at.timestamp()) * 1000) if ball else None


@router.get("/status")
async def status(request: Request) -> dict[str, object]:
    last_ball_age = None
    try:
        last_ball_age = await asyncio.wait_for(_last_ball_age_ms(request), timeout=2)
        db_ok = True
    except Exception:  # a status page must never crash
        db_ok = False
    try:
        redis_ok = bool(await asyncio.wait_for(request.app.state.redis.ping(), timeout=2))
    except Exception:
        redis_ok = False
    return {
        "instance": get_settings().instance_id,
        "db": db_ok,
        "redis": redis_ok,
        "lastBallAgeMs": last_ball_age,
    }
