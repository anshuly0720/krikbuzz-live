"""The messages that travel from the worker to every fan.

Why one place: a ball looks exactly the same in GET /balls, in the WebSocket feed
and in a reconnect replay, because all three use ball_message().
"""

import json
from typing import Any

from redis.asyncio import Redis

from app.models import Ball, InningsSummary

COMMAND_CHANNEL = "cmd:simulator"  # API -> worker


def match_channel(match_id: str) -> str:
    return f"match:{match_id}"  # worker -> every API instance


def ball_message(ball: Ball) -> dict[str, Any]:
    return {
        "type": "ball",
        "seq": ball.seq,
        "matchId": ball.match_id,
        "loop": ball.loop,
        "innings": ball.innings,
        "over": ball.over,
        "ball": ball.ball,
        "batter": ball.batter,
        "nonStriker": ball.non_striker,
        "bowler": ball.bowler,
        "runs": ball.runs,
        "batRuns": ball.bat_runs,
        "extras": ball.extras,
        "extrasType": ball.extras_type,
        "isLegal": ball.is_legal,
        "wicket": ball.wicket,
        "shot": ball.shot,
        "score": ball.score,
        "commentary": ball.commentary,
        "commentarySource": ball.commentary_source,
        "ts": int(ball.created_at.timestamp() * 1000),
    }


def summary_out(row: InningsSummary) -> dict[str, Any]:
    return {
        "loop": row.loop,
        "innings": row.innings,
        "headline": row.headline,
        "highlights": row.highlights,
        "source": row.source,
    }


def encode(message: dict[str, Any]) -> str:
    return json.dumps(message, separators=(",", ":"))


async def publish(redis: Redis, match_id: str, message: dict[str, Any]) -> None:
    await redis.publish(match_channel(match_id), encode(message))
