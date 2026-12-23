"""Over predictions: scoring them, and the leaderboard.

The life of an over (table `overs`):
    open    fans may predict it
    locked  its first ball has been bowled (worker/simulator.py, same transaction as the ball)
    scored  it is complete, every prediction has its points
    void    it will never be bowled, because the innings ended early: no points for anyone

Postgres decides. Redis only keeps a copy of the leaderboard, so that reading it is cheap.
"""

import json
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import Select, case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.cricket.fold import Scorecard
from app.cricket.overs import BUCKETS, EXACT_POINTS, bucket_of, finished_overs, points_for
from app.models import Over, Prediction, User

LEADERBOARD_SIZE = 50
CACHE_SECONDS = 60


# ---- scoring (called by the worker) ----------------------------------------------


async def settle_overs(
    session: AsyncSession, match_id: str, loop: int, scorecard: Scorecard
) -> tuple[list[dict[str, Any]], int]:
    """Score every finished over and void the ones that will never be bowled.

    Safe to repeat: it only touches overs that are still open or locked. So after a crash or
    an error the worker just calls it again. Returns the overs scored now, and how many
    predictions got points.
    """
    scored, predictions = [], 0
    for card in scorecard.innings:
        done = finished_overs(card)
        locked = await session.scalars(
            select(Over.over)
            .where(*_overs(match_id, loop, card.innings), Over.status == "locked")
            .order_by(Over.over)
        )
        for over in [o for o in locked if o in done]:
            runs, bucket = done[over], bucket_of(done[over])
            await session.execute(
                update(Over)
                .where(*_overs(match_id, loop, card.innings), Over.over == over)
                .values(status="scored", runs=runs, bucket=bucket)
            )
            points = {guess: points_for(guess, bucket) for guess in BUCKETS}
            result = await session.execute(
                update(Prediction)
                .where(
                    *_predictions(match_id, loop, card.innings),
                    Prediction.over == over,
                    Prediction.status == "pending",
                )
                .values(status="scored", points=case(points, value=Prediction.bucket))
            )
            predictions += result.rowcount
            scored.append({"innings": card.innings, "over": over, "runs": runs, "bucket": bucket})
        if card.complete:
            await _void(session, match_id, Over.loop == loop, Over.innings == card.innings)
    return scored, predictions


async def void_old_overs(session: AsyncSession, match_id: str, loop: int) -> None:
    """A new match starts: whatever was left open in older ones will never be bowled."""
    await _void(session, match_id, Over.loop < loop)


async def _void(session: AsyncSession, match_id: str, *which: Any) -> None:
    # First the overs: this waits for predictions that are being saved right now, and refuses
    # later ones. Only then the predictions, so none can be left behind.
    await session.execute(
        update(Over)
        .where(Over.match_id == match_id, Over.status.in_(["open", "locked"]), *which)
        .values(status="void")
    )
    await session.execute(
        update(Prediction)
        .where(
            Prediction.match_id == match_id,
            Prediction.status == "pending",
            Over.match_id == Prediction.match_id,
            Over.loop == Prediction.loop,
            Over.innings == Prediction.innings,
            Over.over == Prediction.over,
            Over.status == "void",
        )
        .values(status="void", points=0)
        .execution_options(synchronize_session=False)
    )


def _overs(match_id: str, loop: int, innings: int) -> list[Any]:
    return [Over.match_id == match_id, Over.loop == loop, Over.innings == innings]


def _predictions(match_id: str, loop: int, innings: int) -> list[Any]:
    return [
        Prediction.match_id == match_id,
        Prediction.loop == loop,
        Prediction.innings == innings,
    ]


# ---- leaderboard -----------------------------------------------------------------


def _ranking(match_id: str) -> Select[Any]:
    """Every fan with at least one scored prediction, best first.

    Points count for all matches played so far. Equal points: more exact hits first, then
    whoever started predicting earlier.
    """
    points = func.sum(Prediction.points)
    exact = func.count().filter(Prediction.points == EXACT_POINTS)
    order = (points.desc(), exact.desc(), func.min(Prediction.created_at), User.id)
    return (
        select(
            func.row_number().over(order_by=order).label("rank"),
            User.id.label("user_id"),
            User.name.label("name"),
            points.label("points"),
            func.count().label("predictions"),
            exact.label("exact"),
        )
        .join(User, User.id == Prediction.user_id)
        .where(Prediction.match_id == match_id, Prediction.status == "scored")
        .group_by(User.id, User.name)
    )


def _row(row: Any) -> dict[str, Any]:
    return {
        "rank": row.rank,
        "userId": row.user_id,
        "name": row.name,
        "points": int(row.points),
        "predictions": row.predictions,
        "exact": row.exact,
    }


def _cache_key(match_id: str) -> str:
    return f"leaderboard:{match_id}"


async def refresh_leaderboard(
    session: AsyncSession, redis: Redis, match_id: str
) -> list[dict[str, Any]]:
    ranking = _ranking(match_id).subquery()
    query = select(ranking).order_by(ranking.c.rank).limit(LEADERBOARD_SIZE)
    rows = [_row(row) for row in await session.execute(query)]
    await redis.set(_cache_key(match_id), json.dumps(rows), ex=CACHE_SECONDS)
    return rows


async def leaderboard(session: AsyncSession, redis: Redis, match_id: str) -> list[dict[str, Any]]:
    """The copy in Redis. The worker renews it after every over that had predictions."""
    try:
        if (cached := await redis.get(_cache_key(match_id))) is not None:
            return json.loads(cached)
    except RedisError:
        pass  # refresh_leaderboard() below reports it if Redis is really down
    return await refresh_leaderboard(session, redis, match_id)


async def standing(session: AsyncSession, match_id: str, user_id: int) -> dict[str, Any] | None:
    """One fan's own row, wherever they are in the ranking. None before their first points."""
    ranking = _ranking(match_id).subquery()
    row = (await session.execute(select(ranking).where(ranking.c.user_id == user_id))).first()
    return _row(row) if row else None
