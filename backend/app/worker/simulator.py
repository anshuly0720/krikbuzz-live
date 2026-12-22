"""Keeps the demo match alive: bowls a ball every few seconds, forever.

The order for every ball is fixed: work it out, COMMIT it to Postgres, then
PUBLISH it to Redis. A fan can therefore never see a ball that isn't stored, so
a replay from the database never misses one.
"""

import asyncio
import json
import logging
import random
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.cricket.engine import next_delivery
from app.cricket.fold import Scorecard, fold
from app.cricket.model import Delivery, MatchSetup, load_teams, make_setup
from app.models import Ball, Match, Over
from app.realtime.messages import COMMAND_CHANNEL, ball_message, publish

log = logging.getLogger("simulator")

MATCH_ID = "demo"
MIN_INTERVAL_MS, MAX_INTERVAL_MS = 1000, 2800  # the contract needs a ball at least every 3 s
MAX_PAUSE_SECONDS = 60
KEEP_OLD_LOOP_SECONDS = 60  # fans still reconnecting to the previous match can catch up
BOWL_TIMEOUT_SECONDS = 5
GIVE_UP_SECONDS = 10


def clamp_interval(ms: int) -> float:
    """Milliseconds from settings or an admin -> a safe number of seconds."""
    return min(MAX_INTERVAL_MS, max(MIN_INTERVAL_MS, ms)) / 1000


@dataclass(frozen=True)
class State:
    """Everything needed to bowl the next ball. Replaced only after a successful commit."""

    loop: int
    last_seq: int
    setup: MatchSetup
    balls: list[Delivery]
    card: Scorecard


class Simulator:
    def __init__(
        self, sessionmaker: async_sessionmaker[AsyncSession], redis: Redis, settings: Settings
    ) -> None:
        self.sessionmaker = sessionmaker
        self.redis = redis
        self.overs = settings.overs_per_innings
        self.interval = clamp_interval(settings.ball_interval_ms)
        self.rng = random.Random(settings.sim_seed)
        self.commands: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.state: State | None = None  # None = read it from the database first
        self.next_ball_at = time.monotonic()
        self.delete_old_loops_at = time.monotonic() + KEEP_OLD_LOOP_SECONDS

    # ---- the clock -------------------------------------------------------------

    async def run(self) -> None:
        """Bowl on fixed deadlines, so small delays never add up."""
        failing_since: float | None = None
        while True:
            command = await self._wait_for_command_or_deadline()
            on_schedule = command is None
            action = "next" if on_schedule else command["action"]
            now = time.monotonic()

            if action == "speed":
                self.interval = clamp_interval(command["intervalMs"])
                self.next_ball_at = min(self.next_ball_at, now + self.interval)
                continue
            if action == "pause":
                self.next_ball_at = now + MAX_PAUSE_SECONDS  # resumes by itself
                continue
            if action == "resume":
                self.next_ball_at = now
                continue

            try:
                force = command["event"] if action == "event" else None
                await asyncio.wait_for(
                    self.bowl(force, new_match=action == "reset"), BOWL_TIMEOUT_SECONDS
                )
                failing_since = None
                planned = self.next_ball_at + self.interval if on_schedule else now + self.interval
                self.next_ball_at = max(planned, now)
            except Exception:
                # We can't know how much was saved, so read the truth back from the database.
                # If it keeps failing, exit: Docker starts a fresh worker.
                log.exception("could not bowl a ball")
                self.state = None
                failing_since = failing_since or now
                if now - failing_since > GIVE_UP_SECONDS:
                    raise
                self.next_ball_at = now + 0.5

    async def _wait_for_command_or_deadline(self) -> dict[str, Any] | None:
        timeout = max(0.0, self.next_ball_at - time.monotonic())
        try:
            return await asyncio.wait_for(self.commands.get(), timeout)
        except TimeoutError:
            return None

    async def listen_for_commands(self) -> None:
        """Admin commands arrive from the API over Redis."""
        async with self.redis.pubsub() as pubsub:
            await pubsub.subscribe(COMMAND_CHANNEL)
            async for message in pubsub.listen():
                if message["type"] == "message":
                    log.info("command: %s", message["data"])
                    self.commands.put_nowait(json.loads(message["data"]))

    # ---- one ball --------------------------------------------------------------

    async def bowl(self, force: str | None = None, new_match: bool = False) -> None:
        messages: list[dict[str, Any]] = []
        async with self.sessionmaker() as session, session.begin():
            state = self.state or await self._load(session)
            if state is None or state.card.result or new_match:
                state = await self._start_loop(session, state)
                messages.append({"type": "loop_start", "loop": state.loop})

            delivery = next_delivery(state.card, state.setup, self.rng, force)
            await self._lock_over(session, state, delivery)

            balls = [*state.balls, delivery]
            card = fold(balls, state.setup)
            ball = Ball(
                **asdict(delivery),
                match_id=MATCH_ID,
                seq=state.last_seq + 1,
                loop=state.loop,
                score=card.innings[delivery.innings - 1].score(),
                created_at=datetime.now(UTC),
            )
            session.add(ball)
            await self._delete_old_loops(session, state.loop)
        # Leaving the block committed the transaction: the ball is stored for good.

        self.state = State(state.loop, ball.seq, state.setup, balls, card)
        messages.append(ball_message(ball))
        if card.result:
            messages.append({"type": "match_end", "loop": state.loop, "result": card.result})
        for message in messages:
            await publish(self.redis, MATCH_ID, message)

    async def _load(self, session: AsyncSession) -> State | None:
        """Continue the match in the database. None = a new match has to start."""
        match = await session.get(Match, MATCH_ID)
        if match is None or match.loop == 0 or match.overs_per_innings != self.overs:
            return None
        balls = list(
            await session.scalars(
                select(Ball)
                .where(Ball.match_id == MATCH_ID, Ball.loop == match.loop)
                .order_by(Ball.seq)
            )
        )
        if not balls:
            return None
        setup = make_setup(match.batting_first, match.overs_per_innings)
        log.info("continuing loop %d after seq %d", match.loop, balls[-1].seq)
        return State(match.loop, balls[-1].seq, setup, balls, fold(balls, setup))

    async def _start_loop(self, session: AsyncSession, previous: State | None) -> State:
        """Toss, then create this match's overs, all open for predictions."""
        team_a, team_b = load_teams()
        match = await session.get(Match, MATCH_ID)
        if match is None:
            match = Match(
                id=MATCH_ID,
                title=f"{team_a.name} vs {team_b.name}",
                team_a=team_a.name,
                team_b=team_b.name,
                is_looping=True,
                loop=0,
            )
            session.add(match)
        match.loop += 1
        match.overs_per_innings = self.overs
        match.batting_first = self.rng.choice([team_a.name, team_b.name])
        await session.flush()
        session.add_all(
            Over(match_id=MATCH_ID, loop=match.loop, innings=innings, over=over)
            for innings in (1, 2)
            for over in range(self.overs)
        )

        # seq never goes back, not even for a new match
        last_seq = previous.last_seq if previous else await self._highest_seq(session)
        self.delete_old_loops_at = time.monotonic() + KEEP_OLD_LOOP_SECONDS
        setup = make_setup(match.batting_first, self.overs)
        log.info("loop %d starts, %s bat first", match.loop, match.batting_first)
        return State(match.loop, last_seq, setup, [], fold([], setup))

    async def _highest_seq(self, session: AsyncSession) -> int:
        return (
            await session.scalar(select(func.max(Ball.seq)).where(Ball.match_id == MATCH_ID)) or 0
        )

    async def _lock_over(self, session: AsyncSession, state: State, delivery: Delivery) -> None:
        """Close predictions in the same transaction that stores the over's first ball."""
        bowled = state.card.current.over_summaries
        if bowled and bowled[-1].over == delivery.over:
            return  # the over has already started
        await session.execute(
            update(Over)
            .where(
                Over.match_id == MATCH_ID,
                Over.loop == state.loop,
                Over.innings == delivery.innings,
                Over.over == delivery.over,
            )
            .values(status="locked")
        )

    async def _delete_old_loops(self, session: AsyncSession, loop: int) -> None:
        """Keep only the current match, so replaying from seq 0 stays small and fast."""
        if time.monotonic() >= self.delete_old_loops_at:
            await session.execute(delete(Ball).where(Ball.match_id == MATCH_ID, Ball.loop < loop))
            self.delete_old_loops_at = float("inf")  # until the next loop starts
