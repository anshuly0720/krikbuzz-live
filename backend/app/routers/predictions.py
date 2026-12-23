"""Fans predict the runs in an over before it starts, and collect points."""

from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import CurrentUser, RedisClient, Session
from app.errors import api_error
from app.models import Over, Prediction
from app.services.matches import get_match
from app.services.predictions import leaderboard, standing

router = APIRouter(prefix="/api/matches/{match_id}", tags=["predictions"])

HISTORY = 40  # a whole match has 40 overs


class PredictionIn(BaseModel):
    innings: Literal[1, 2]
    over: int  # counts from 0, like `over` in the balls
    bucket: Literal["0-5", "6-10", "11+"]


def _prediction_out(prediction: Prediction) -> dict[str, Any]:
    return {
        "id": prediction.id,
        "loop": prediction.loop,
        "innings": prediction.innings,
        "over": prediction.over,
        "bucket": prediction.bucket,
        "status": prediction.status,
        "points": prediction.points,
    }


@router.post("/predictions", status_code=201)
async def predict(
    match_id: str, body: PredictionIn, user: CurrentUser, session: Session
) -> dict[str, Any]:
    match = await get_match(session, match_id)
    if not 0 <= body.over < match.overs_per_innings:
        raise api_error(422, "no_such_over", f"Overs run from 0 to {match.overs_per_innings - 1}.")

    # FOR SHARE and the worker's UPDATE exclude each other. Either we come first, and the
    # over's first ball waits until this prediction is saved, or the ball comes first, and we
    # wait, then see "locked". A prediction can't slip in between.
    status = await session.scalar(
        select(Over.status)
        .where(
            Over.match_id == match_id,
            Over.loop == match.loop,
            Over.innings == body.innings,
            Over.over == body.over,
        )
        .with_for_update(read=True)
    )
    if status != "open":
        raise api_error(409, "over_locked", "This over can't be predicted any more.")

    prediction = Prediction(
        user_id=user.id,
        match_id=match_id,
        loop=match.loop,
        innings=body.innings,
        over=body.over,
        bucket=body.bucket,
        status="pending",
    )
    session.add(prediction)
    try:
        await session.commit()
    except IntegrityError:
        # The database refuses a second one, even if both requests arrive at the same moment
        # on two different API instances
        raise api_error(409, "duplicate", "You have already predicted this over.") from None
    return {"prediction": _prediction_out(prediction)}


@router.get("/predictions")
async def my_predictions(match_id: str, user: CurrentUser, session: Session) -> dict[str, Any]:
    """The fan's own predictions in the current match, newest over first, and their rank."""
    match = await get_match(session, match_id)
    rows = await session.scalars(
        select(Prediction)
        .where(
            Prediction.match_id == match_id,
            Prediction.loop == match.loop,
            Prediction.user_id == user.id,
        )
        .order_by(Prediction.innings.desc(), Prediction.over.desc())
        .limit(HISTORY)
    )
    return {
        "predictions": [_prediction_out(row) for row in rows],
        "standing": await standing(session, match_id, user.id),
    }


@router.get("/leaderboard")
async def get_leaderboard(match_id: str, session: Session, redis: RedisClient) -> dict[str, Any]:
    await get_match(session, match_id)
    return {"leaderboard": await leaderboard(session, redis, match_id)}
