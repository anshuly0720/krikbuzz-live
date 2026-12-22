"""Database tables (SQLAlchemy ORM models).

Why: one class per table, and the rules that must never break live in the
database itself (primary keys, unique and check constraints). Two requests
racing on two API instances therefore can't both slip past a check in Python.
Postgres is the source of truth; Redis only holds copies and counters.

Reading the type hints: Mapped[str] is NOT NULL, Mapped[str | None] may be NULL.
"""

from datetime import datetime
from typing import Annotated, Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# Column definitions shared by several tables
CreatedAt = Annotated[datetime, mapped_column(server_default=func.now())]
MatchId = Annotated[str, mapped_column(ForeignKey("matches.id"))]
UserId = Annotated[int, mapped_column(ForeignKey("users.id"))]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('fan', 'admin')", name="role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)  # always stored in lower case
    name: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(server_default="fan")
    created_at: Mapped[CreatedAt]


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (CheckConstraint("status IN ('live', 'finished')", name="status"),)

    id: Mapped[str] = mapped_column(primary_key=True)  # e.g. "demo"
    title: Mapped[str]
    team_a: Mapped[str]
    team_b: Mapped[str]
    overs_per_innings: Mapped[int]
    status: Mapped[str] = mapped_column(server_default="live")
    # The demo match repeats forever; each complete match is one "loop"
    is_looping: Mapped[bool] = mapped_column(server_default="false")
    loop: Mapped[int] = mapped_column(server_default="0")
    batting_first: Mapped[str | None]  # toss result of the current loop
    created_at: Mapped[CreatedAt]


class Ball(Base):
    """One delivery.

    (match_id, seq) is the primary key: a sequence number can never repeat, and
    "every ball after seq N, in order" (the reconnect query) is a direct index lookup.
    """

    __tablename__ = "balls"
    __table_args__ = (
        CheckConstraint("innings IN (1, 2)", name="innings"),
        Index(None, "match_id", "loop"),
    )

    match_id: Mapped[MatchId] = mapped_column(primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    loop: Mapped[int]
    innings: Mapped[int]
    over: Mapped[int]  # 0-based: the first over is 0
    ball: Mapped[int]  # legal balls bowled in this over, after this delivery
    batter: Mapped[str]
    non_striker: Mapped[str]
    bowler: Mapped[str]
    runs: Mapped[int]  # total off the delivery = bat_runs + extras
    bat_runs: Mapped[int]
    extras: Mapped[int]
    extras_type: Mapped[str | None]  # wide | noball | bye | legbye
    is_legal: Mapped[bool]
    # none_as_null: "no wicket" is stored as SQL NULL, not as the JSON value null
    wicket: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    shot: Mapped[str | None]
    score: Mapped[dict[str, Any]] = mapped_column(JSONB)  # the scoreboard right after this ball
    commentary: Mapped[str | None]  # filled in later, so it never blocks the live feed
    commentary_source: Mapped[str | None]  # ai | fallback
    created_at: Mapped[CreatedAt]


class Over(Base):
    """One row per over. Its status decides whether fans may still predict it."""

    __tablename__ = "overs"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'locked', 'scored', 'void')", name="status"),
        CheckConstraint("innings IN (1, 2)", name="innings"),
    )

    match_id: Mapped[MatchId] = mapped_column(primary_key=True)
    loop: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    innings: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    over: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    status: Mapped[str] = mapped_column(server_default="open")
    runs: Mapped[int | None]
    bucket: Mapped[str | None]


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        # One prediction per fan per over. The over comes first, so "all predictions
        # for this over" (needed for scoring) can use the same index.
        UniqueConstraint("match_id", "loop", "innings", "over", "user_id"),
        # You can only predict an over that exists
        ForeignKeyConstraint(
            ["match_id", "loop", "innings", "over"],
            ["overs.match_id", "overs.loop", "overs.innings", "overs.over"],
        ),
        CheckConstraint("bucket IN ('0-5', '6-10', '11+')", name="bucket"),
        CheckConstraint("status IN ('pending', 'scored', 'void')", name="status"),
        Index(None, "match_id", "user_id"),  # leaderboard: total points per fan
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UserId]
    match_id: Mapped[str]
    loop: Mapped[int]
    innings: Mapped[int]
    over: Mapped[int]
    bucket: Mapped[str]
    points: Mapped[int | None]  # NULL until the over is scored
    status: Mapped[str] = mapped_column(server_default="pending")
    created_at: Mapped[CreatedAt]


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (Index(None, "match_id", "id"),)  # latest messages of a match

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[MatchId]
    user_id: Mapped[UserId]
    text: Mapped[str]
    created_at: Mapped[CreatedAt]


class ModerationLog(Base):
    """Every blocked chat message, and which check blocked it."""

    __tablename__ = "moderation_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[MatchId]
    user_id: Mapped[UserId]
    text: Mapped[str]
    reason: Mapped[str]
    source: Mapped[str]  # local | llm
    created_at: Mapped[CreatedAt]


class InningsSummary(Base):
    __tablename__ = "innings_summaries"
    __table_args__ = (UniqueConstraint("match_id", "loop", "innings"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[MatchId]
    loop: Mapped[int]
    innings: Mapped[int]
    headline: Mapped[str]
    highlights: Mapped[list[Any]] = mapped_column(JSONB)  # three short strings
    source: Mapped[str]  # ai | fallback
    created_at: Mapped[CreatedAt]


class PushSubscription(Base):
    """A browser that asked for wicket notifications (Web Push)."""

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[MatchId]
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # NULL = not logged in
    endpoint: Mapped[str] = mapped_column(unique=True)
    p256dh: Mapped[str]
    auth: Mapped[str]
    last_sent_at: Mapped[datetime | None]
    created_at: Mapped[CreatedAt]


class LlmCall(Base):
    """One row per LLM request, to track cost, speed and failures."""

    __tablename__ = "llm_calls"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str]
    model: Mapped[str]
    purpose: Mapped[str]  # commentary | ask | moderation | summary
    prompt_tokens: Mapped[int | None]
    completion_tokens: Mapped[int | None]
    latency_ms: Mapped[int]
    outcome: Mapped[str]  # ok | timeout | error | rejected
    created_at: Mapped[CreatedAt] = mapped_column(index=True)
