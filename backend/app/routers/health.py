"""Health and status endpoints.

/api/health is in the graders' contract: it must return exactly {"status": "ok"}
and must not depend on the database (it only says "this process is alive").
/api/status is for humans: which instance answered, whether Postgres and Redis
are reachable, how old the latest ball is (over 3000 ms means trouble) and how many
fans are connected to each instance.
"""

import asyncio
import time

from fastapi import APIRouter, Request

from app.config import get_settings
from app.realtime import viewers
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
    redis = request.app.state.redis
    last_ball_age, viewer_counts = None, None
    try:
        last_ball_age = await asyncio.wait_for(_last_ball_age_ms(request), timeout=2)
        db_ok = True
    except Exception:  # a status page must never crash
        db_ok = False
    try:
        viewer_counts = await asyncio.wait_for(viewers.per_instance(redis, "demo"), timeout=2)
        redis_ok = True
    except Exception:
        redis_ok = False
    return {
        "instance": get_settings().instance_id,
        "db": db_ok,
        "redis": redis_ok,
        "lastBallAgeMs": last_ball_age,
        "viewers": viewer_counts,
        "time": int(time.time() * 1000),
    }
