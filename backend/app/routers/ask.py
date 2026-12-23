"""Ask the match, and the summaries of the innings."""

from typing import Annotated, Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select

from app.ai.ask import ask
from app.deps import OptionalUserId, RedisClient, Session, client_ip
from app.errors import too_many_requests
from app.models import InningsSummary
from app.realtime.messages import summary_out
from app.schemas import NO_NUL
from app.services import ratelimit
from app.services.matches import balls_of_current_match, get_match

router = APIRouter(prefix="/api/matches/{match_id}", tags=["ai"])

QUESTIONS_PER_MINUTE = 30


class QuestionIn(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300, pattern=NO_NUL)
    ]


@router.post("/ask")
async def ask_the_match(
    match_id: str,
    body: QuestionIn,
    request: Request,
    session: Session,
    redis: RedisClient,
    user_id: OptionalUserId,
) -> dict[str, Any]:
    """Works without a login, too. `source` says how the answer was made."""
    match = await get_match(session, match_id)
    who = f"user:{user_id}" if user_id else f"ip:{client_ip(request)}"
    if wait := await ratelimit.hit(redis, f"ask:{who}", QUESTIONS_PER_MINUTE, 60):
        raise too_many_requests(wait)

    balls, setup = await balls_of_current_match(session, match)
    last_seq = balls[-1].seq if balls else 0
    # Give the database connection back before waiting for the AI: there are only a few
    await session.close()
    answer = await ask(
        request.app.state.llm, redis, balls, setup, body.question, f"{match_id}:{last_seq}"
    )
    return {"answer": answer.answer, "source": answer.source, "refused": answer.refused}


@router.get("/summaries")
async def summaries(match_id: str, session: Session) -> dict[str, Any]:
    """The last three finished innings, newest first. The first can be from the match before."""
    await get_match(session, match_id)
    rows = await session.scalars(
        select(InningsSummary)
        .where(InningsSummary.match_id == match_id)
        .order_by(InningsSummary.loop.desc(), InningsSummary.innings.desc())
        .limit(3)
    )
    return {"summaries": [summary_out(row) for row in rows]}
