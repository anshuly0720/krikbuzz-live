"""Matches, the ball feed and the admin simulator control."""

import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, BeforeValidator, model_validator
from sqlalchemy import select

from app.cricket.overs import next_open_over
from app.deps import AdminUser, RedisClient, Session
from app.errors import api_error, too_many_requests
from app.models import Match
from app.realtime import viewers
from app.realtime.messages import COMMAND_CHANNEL, ball_message
from app.services import ratelimit
from app.services.matches import balls_after, get_match, latest_ball, load_scorecard

router = APIRouter(prefix="/api/matches", tags=["matches"])

MAX_SEQ = 2**63 - 1  # the largest number a Postgres BIGINT can hold
# "?since=" with nothing behind it counts as not given, as on the WebSocket
Since = Annotated[int, BeforeValidator(lambda value: value or 0), Query(le=MAX_SEQ)]


def _match_info(match: Match) -> dict[str, Any]:
    return {
        "id": match.id,
        "title": match.title,
        "teamA": match.team_a,
        "teamB": match.team_b,
        "oversPerInnings": match.overs_per_innings,
        "status": match.status,
        "loop": match.loop,
        "battingFirst": match.batting_first,
    }


@router.get("")
async def list_matches(session: Session) -> dict[str, Any]:
    matches = []
    for match in await session.scalars(select(Match).order_by(Match.created_at)):
        ball = await latest_ball(session, match.id)
        matches.append(
            _match_info(match)
            | {
                "innings": ball.innings if ball else None,
                "score": ball.score if ball else None,
                "lastSeq": ball.seq if ball else 0,
            }
        )
    return {"matches": matches}


@router.get("/{match_id}")
async def match_detail(match_id: str, session: Session) -> dict[str, Any]:
    match = await get_match(session, match_id)
    scorecard, last_seq = await load_scorecard(session, match)
    return {
        "match": _match_info(match),
        "scorecard": scorecard.model_dump(by_alias=True),
        "lastSeq": last_seq,
        "predictionWindow": next_open_over(scorecard),
    }


@router.get("/{match_id}/balls")
async def match_balls(
    match_id: str,
    session: Session,
    redis: RedisClient,
    since: Since = 0,
) -> dict[str, Any]:
    """Contract: every stored ball with seq > since, in order. A negative `since` means 0."""
    await get_match(session, match_id)
    if since > 0:
        await viewers.note_polling(redis, match_id)
    balls = await balls_after(session, match_id, max(since, 0))
    return {"balls": [ball_message(ball) for ball in balls]}


class SimulateIn(BaseModel):
    """All fields are optional: an empty request bowls the next ball right away."""

    action: Literal["next", "event", "speed", "pause", "resume", "reset"] = "next"
    event: Literal["four", "six", "wicket", "wide", "noball"] | None = None
    intervalMs: int | None = None  # noqa: N815  (named as in the JSON)

    @model_validator(mode="after")
    def check(self) -> "SimulateIn":
        if self.event and self.action == "next":
            self.action = "event"
        if self.action == "event" and self.event is None:
            raise ValueError("action 'event' needs an event")
        if self.action == "speed" and self.intervalMs is None:
            raise ValueError("action 'speed' needs intervalMs")
        return self


@router.post("/{match_id}/simulate", status_code=202)
async def simulate(
    match_id: str,
    admin: AdminUser,
    session: Session,
    redis: RedisClient,
    body: SimulateIn | None = None,
) -> dict[str, Any]:
    """Admin only. The API never bowls: it asks the worker to, over Redis."""
    await get_match(session, match_id)
    command = body or SimulateIn()

    # The admin login is public (it's in the README), so nobody may stop the demo for long
    wait = await ratelimit.hit(redis, f"simulate:{admin.id}", 60, 60)
    if not wait and command.action == "pause":
        wait = await ratelimit.hit(redis, "simulate:pause", 1, 600)
    if wait:
        raise too_many_requests(wait)

    workers = await redis.publish(COMMAND_CHANNEL, json.dumps(command.model_dump()))
    if workers == 0:
        raise api_error(503, "simulator_offline", "The simulator is restarting. Try again.")
    return {"accepted": True, "action": command.action}
