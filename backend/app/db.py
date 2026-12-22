"""Database engine and session factory (SQLAlchemy 2.0, async).

Why: the engine owns the connection pool, so we create ONE per process (in the
app lifespan). Sessions are cheap and opened per request. Base is the parent
class of every ORM model; Alembic reads Base.metadata to generate migrations.
"""

from datetime import datetime

from sqlalchemy import DateTime, MetaData, Text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

# Predictable constraint names (e.g. "uq_users_email"), so our code can tell which
# rule was broken and a later migration can drop a constraint by name.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Parent class for all ORM models (see app/models.py)."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # Python type -> Postgres type, so models only need the Python type hint
    type_annotation_map = {str: Text, datetime: DateTime(timezone=True)}


def make_engine(database_url: str) -> AsyncEngine:
    # Creating the engine does not connect yet; the first query does.
    return create_async_engine(database_url, pool_size=10, max_overflow=5, pool_pre_ping=True)


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
