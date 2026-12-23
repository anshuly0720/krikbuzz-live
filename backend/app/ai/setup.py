"""Builds the AI client from the settings. The API instances and the worker both use it."""

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.fake import FakeLlm
from app.ai.llm import Llm, RedisBudget, log_to_database
from app.config import Settings


def make_llm(
    settings: Settings, redis: Redis, sessionmaker: async_sessionmaker[AsyncSession]
) -> Llm | FakeLlm:
    if settings.fake_llm:
        return FakeLlm()
    keys = {
        "google": settings.gemini_api_key.get_secret_value().strip(),
        "groq": settings.groq_api_key.get_secret_value().strip(),
    }
    return Llm(keys, RedisBudget(redis), log_to_database(sessionmaker))
