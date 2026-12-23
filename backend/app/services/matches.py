"""Reading matches and balls from the database (shared by the routes)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cricket.fold import Scorecard, fold
from app.cricket.model import MatchSetup, make_setup
from app.errors import api_error
from app.models import Ball, Match


async def get_match(session: AsyncSession, match_id: str) -> Match:
    match = None if "\x00" in match_id else await session.get(Match, match_id)
    if match is None:
        raise api_error(404, "match_not_found", "There is no such match.")
    return match


async def balls_after(session: AsyncSession, match_id: str, seq: int) -> list[Ball]:
    """Every stored ball after `seq`, oldest first: the query behind every replay."""
    rows = await session.scalars(
        select(Ball).where(Ball.match_id == match_id, Ball.seq > seq).order_by(Ball.seq)
    )
    return list(rows)


async def latest_ball(session: AsyncSession, match_id: str) -> Ball | None:
    return await session.scalar(
        select(Ball).where(Ball.match_id == match_id).order_by(Ball.seq.desc()).limit(1)
    )


async def balls_of_current_match(
    session: AsyncSession, match: Match
) -> tuple[list[Ball], MatchSetup]:
    rows = await session.scalars(
        select(Ball).where(Ball.match_id == match.id, Ball.loop == match.loop).order_by(Ball.seq)
    )
    setup = make_setup(match.batting_first or match.team_a, match.overs_per_innings)
    return list(rows), setup


async def load_scorecard(session: AsyncSession, match: Match) -> tuple[Scorecard, int]:
    """The scorecard of the match being played now, and the seq of its last ball."""
    balls, setup = await balls_of_current_match(session, match)
    return fold(balls, setup), balls[-1].seq if balls else 0
