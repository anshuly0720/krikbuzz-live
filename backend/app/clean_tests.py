"""Deletes what the contract tests and evaluations left behind: fans called "Test Fan" with
points on the leaderboard, and chat messages like "message 0". Real fans are never touched.

Their addresses all end in @krik.test, which can't be a real one (.test is reserved).
Run on the server:  docker compose exec api-1 python -m app.clean_tests
"""

import asyncio

from redis.asyncio import Redis
from sqlalchemy import delete, func, select

from app.config import get_settings
from app.db import make_engine, make_sessionmaker
from app.models import ChatMessage, Match, ModerationLog, Prediction, PushSubscription, User
from app.services.predictions import refresh_leaderboard

TEST_ADDRESS = "%@krik.test"


async def clean() -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    redis = Redis.from_url(settings.redis_url)
    async with make_sessionmaker(engine)() as session, session.begin():
        testers = select(User.id).where(User.email.like(TEST_ADDRESS)).scalar_subquery()
        number = await session.scalar(
            select(func.count()).select_from(User).where(User.email.like(TEST_ADDRESS))
        )
        for table in (Prediction, ChatMessage, ModerationLog, PushSubscription):
            await session.execute(delete(table).where(table.user_id.in_(testers)))
        await session.execute(delete(User).where(User.email.like(TEST_ADDRESS)))
        for match_id in await session.scalars(select(Match.id)):
            await refresh_leaderboard(session, redis, match_id)
    await redis.aclose()
    await engine.dispose()
    print(f"deleted {number} test fans with their guesses and messages")


if __name__ == "__main__":
    asyncio.run(clean())
