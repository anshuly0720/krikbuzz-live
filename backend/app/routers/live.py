"""The live feed: WS /ws?matchId=<id>&since=<seq>

With `since` (a reconnecting fan): every ball after it, in order, then "hello", then live.
Without it (a new fan): "hello" and the current scorecard, then live.
Only balls have a "seq". The other message types are listed in ARCHITECTURE.md.
"""

import re

from fastapi import APIRouter, WebSocket

from app.models import Match
from app.realtime.connection import Connection
from app.realtime.hub import Hub
from app.realtime.messages import ball_message, encode
from app.routers.matches import MAX_SEQ
from app.services.matches import balls_after, latest_ball, load_scorecard

router = APIRouter()

BAD_SINCE = 4400
UNKNOWN_MATCH = 4404


def parse_since(value: str | None) -> int | None:
    """None = not given. A negative number means 0, as in GET /balls."""
    if not value:
        return None
    if not re.fullmatch(r"-?[0-9]{1,19}", value) or int(value) > MAX_SEQ:
        raise ValueError("since must be a whole number")
    return max(int(value), 0)


@router.websocket("/ws")
async def live(websocket: WebSocket) -> None:
    # Accept first: a browser can only read our close code on an open connection
    await websocket.accept()
    match_id = websocket.query_params.get("matchId", "")
    try:
        since = parse_since(websocket.query_params.get("since"))
    except ValueError as error:
        return await websocket.close(BAD_SINCE, str(error))

    # Not the Session dependency: it would hold a database connection for as long as the
    # fan watches, and 15 fans would use up the pool. Open one only while we need it.
    sessionmaker = websocket.app.state.sessionmaker
    hub: Hub = websocket.app.state.hub

    async with sessionmaker() as session:
        if "\x00" in match_id or await session.get(Match, match_id) is None:
            return await websocket.close(UNKNOWN_MATCH, "there is no such match")
        newest = await latest_ball(session, match_id)
    room = hub.room(match_id, newest.seq if newest else 0)

    def hello(last_seq: int) -> str:
        return encode(
            {
                "type": "hello",
                "matchId": match_id,
                "instance": hub.instance,
                "lastSeq": last_seq,
                "viewers": room.viewers,
            }
        )

    async def replay() -> tuple[list[str], int]:
        async with sessionmaker() as session:
            balls = await balls_after(session, match_id, since)
            if balls:
                last_seq = balls[-1].seq
            else:
                # A `since` from the future means our data was reset. Continue from what we
                # have; the client sees that lastSeq is lower than its own and starts over.
                newest = await latest_ball(session, match_id)
                last_seq = min(since, newest.seq if newest else 0)
        return [encode(ball_message(ball)) for ball in balls] + [hello(last_seq)], last_seq

    async def snapshot() -> tuple[list[str], int]:
        async with sessionmaker() as session:
            match = await session.get(Match, match_id)
            scorecard, last_seq = await load_scorecard(session, match)
        card = scorecard.model_dump(by_alias=True)
        message = {"type": "snapshot", "loop": match.loop, "scorecard": card}
        return [hello(last_seq), encode(message)], last_seq

    await Connection(websocket).serve(room, snapshot if since is None else replay)
