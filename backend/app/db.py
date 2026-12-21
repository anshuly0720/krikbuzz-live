"""Database engine and session factory (SQLAlchemy 2.0, async).

Why: the engine owns the connection pool, so we create ONE per process (in the
app lifespan). Sessions are cheap and opened per request. Base is the parent
class of every ORM model; Alembic reads Base.metadata to generate migrations.
"""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Parent class for all ORM models (tables arrive on Day 1)."""


def make_engine(database_url: str) -> AsyncEngine:
    # Creating the engine does not connect yet; the first query does.
    return create_async_engine(database_url, pool_size=10, max_overflow=5, pool_pre_ping=True)


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
