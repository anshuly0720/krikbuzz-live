"""Numbers for the admin page."""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, select

from app.deps import AdminUser, Session
from app.models import LlmCall, PushSubscription

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/overview")
async def overview(admin: AdminUser, session: Session) -> dict[str, Any]:
    """AI requests in the last 24 hours, and how many browsers want wicket alerts."""
    a_day_ago = datetime.now(UTC) - timedelta(days=1)
    rows = await session.execute(
        select(
            LlmCall.purpose,
            LlmCall.model,
            func.count(),
            func.count().filter(LlmCall.outcome == "ok"),
            func.avg(LlmCall.latency_ms).filter(LlmCall.outcome == "ok"),
        )
        .where(LlmCall.created_at > a_day_ago)
        .group_by(LlmCall.purpose, LlmCall.model)
        .order_by(LlmCall.purpose, func.count().desc())
    )
    alerts = await session.scalar(select(func.count()).select_from(PushSubscription))
    return {
        "ai": [
            {"job": job, "model": model, "requests": total, "ok": ok, "ms": round(ms or 0)}
            for job, model, total, ok, ms in rows
        ],
        "wicketAlerts": alerts,
    }
