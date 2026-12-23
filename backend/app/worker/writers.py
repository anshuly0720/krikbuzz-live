"""The two AI writers in the worker: commentary for every ball, summaries for every innings.

They run next to the simulator and can never slow it down: a ball is saved and published
first, and only then handed over. Whatever goes wrong here is logged and forgotten.
The AI is only used while somebody is watching. The match runs day and night, and lines
nobody reads would use up the free requests before the first fan arrives.
"""

import asyncio
import json
import logging
from typing import Any, Protocol

from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai import commentary, summary
from app.ai.catalog import COMMENTARY, SUMMARY
from app.ai.facts import as_text
from app.ai.fake import FakeLlm
from app.ai.llm import AiUnavailable, Llm
from app.cricket.fold import InningsCard, Scorecard
from app.cricket.model import Delivery
from app.models import Ball, InningsSummary
from app.realtime import viewers
from app.realtime.messages import publish, summary_out

log = logging.getLogger("writers")

BALLS_PER_REQUEST = 3
LONGEST_QUEUE = 6  # more waiting than this: the AI is too slow, so use prepared lines
SUMMARY_ATTEMPTS = 3


class MatchState(Protocol):
    loop: int
    card: Scorecard


class Writers:
    def __init__(
        self,
        match_id: str,
        llm: Llm | FakeLlm,
        sessionmaker: async_sessionmaker[AsyncSession],
        redis: Redis,
    ) -> None:
        self.match_id, self.llm, self.sessionmaker, self.redis = match_id, llm, sessionmaker, redis
        self.watched = False
        self.balls: asyncio.Queue[tuple[int, Delivery]] = asyncio.Queue()
        # Summaries built by code that the AI may still improve: (loop, innings) -> facts, tries
        self.to_improve: dict[tuple[int, int], tuple[dict[str, Any], int]] = {}

    async def run(self) -> None:
        await self._finish_old_balls()
        await asyncio.gather(
            self._forever(self._look_for_viewers, pause=3),
            self._forever(self._write_commentary),
            self._forever(self._improve_a_summary, pause=2),
        )

    async def _forever(self, step, pause: float = 0) -> None:
        while True:
            try:
                await step()
            except Exception:
                log.exception("%s failed", step.__name__)
                await asyncio.sleep(1)
            await asyncio.sleep(pause)

    async def _look_for_viewers(self) -> None:
        self.watched = await viewers.anyone_watching(self.redis, self.match_id)

    # ---- commentary ------------------------------------------------------------

    def line_for(self, ball: Delivery, seq: int) -> str | None:
        """The prepared line for this ball, or None if the AI is going to write one."""
        if self.watched and self.balls.qsize() < LONGEST_QUEUE:
            if self.llm.ready(COMMENTARY, moment=commentary.is_moment(ball)):
                return None
        return commentary.prepared_line(ball, seq)

    def hand_over(self, ball: Delivery, seq: int) -> None:
        """Called after the ball has been published."""
        self.balls.put_nowait((seq, ball))

    async def _write_commentary(self) -> None:
        batch = [await self.balls.get()]
        while len(batch) < BALLS_PER_REQUEST and not self.balls.empty():
            batch.append(self.balls.get_nowait())

        written: dict[int, str] = {}
        moment = any(commentary.is_moment(ball) for _, ball in batch)
        facts = [commentary.facts_for_ai(ball, seq) for seq, ball in batch]
        try:
            reply = await self.llm.ask(COMMENTARY, commentary.RULES, json.dumps(facts), moment)
            for line in reply.get("lines") or []:
                if isinstance(line, dict) and isinstance(line.get("seq"), int):
                    written[line["seq"]] = line.get("text")
        except AiUnavailable:
            pass  # every ball gets its prepared line below

        lines = []
        for seq, ball in batch:
            if commentary.check_line(written.get(seq), ball):
                lines.append((seq, commentary.tidy(written[seq]), "ai"))
            else:
                if seq in written:
                    log.info("refused a line for ball %d: %s", seq, written[seq])
                lines.append((seq, commentary.prepared_line(ball, seq), "prepared"))
        await self._save_and_publish(lines)

    async def _save_and_publish(self, lines: list[tuple[int, str, str]]) -> None:
        async with self.sessionmaker() as session, session.begin():
            for seq, text, source in lines:
                await session.execute(
                    update(Ball)
                    .where(Ball.match_id == self.match_id, Ball.seq == seq)
                    .values(commentary=text, commentary_source=source)
                )
        for seq, text, source in lines:
            message = {"type": "commentary", "ballSeq": seq, "text": text, "source": source}
            await publish(self.redis, self.match_id, message)

    async def _finish_old_balls(self) -> None:
        """Balls that were waiting for a line when the last worker stopped."""
        try:
            async with self.sessionmaker() as session:
                balls = await session.scalars(
                    select(Ball)
                    .where(Ball.match_id == self.match_id, Ball.commentary.is_(None))
                    .order_by(Ball.seq)
                )
                lines = [(b.seq, commentary.prepared_line(b, b.seq), "prepared") for b in balls]
            await self._save_and_publish(lines)
        except Exception:
            log.exception("could not finish the old balls")

    # ---- summaries -------------------------------------------------------------

    async def innings_ended(self, state: MatchState | None) -> None:
        """Save and publish the prepared summary of every finished innings. Safe to repeat."""
        try:
            for innings in state.card.innings if state else []:
                if not innings.complete:
                    continue
                result = state.card.result if innings.innings == 2 else None
                async with self.sessionmaker() as session, session.begin():
                    row = await self._insert_prepared(session, state.loop, innings, result)
                    message = {"type": "innings_summary"} | summary_out(row) if row else None
                if message:
                    facts = summary.summary_facts(innings, result)
                    self.to_improve[state.loop, innings.innings] = (facts, 0)
                    await publish(self.redis, self.match_id, message)
        except Exception:  # a missing summary must never stop the match
            log.exception("could not save a summary")

    async def _insert_prepared(
        self, session: AsyncSession, loop: int, innings: InningsCard, result: str | None
    ) -> InningsSummary | None:
        headline, highlights = summary.prepared_summary(innings, result)
        return await session.scalar(
            insert(InningsSummary)
            .values(
                match_id=self.match_id,
                loop=loop,
                innings=innings.innings,
                headline=headline,
                highlights=highlights,
                source="prepared",
            )
            .on_conflict_do_nothing()
            .returning(InningsSummary)
        )

    async def _improve_a_summary(self) -> None:
        if not self.watched or not self.to_improve:
            return
        newest = max(self.to_improve)
        for old in [key for key in self.to_improve if key[0] < newest[0] - 1]:
            del self.to_improve[old]
        facts, tries = self.to_improve.pop(newest)
        try:
            reply = await self.llm.ask(SUMMARY, summary.RULES, f"FACTS: {as_text(facts)}")
            checked = summary.check_summary(reply, facts)
        except AiUnavailable:
            checked = None
        if checked is None:
            if tries + 1 < SUMMARY_ATTEMPTS:
                self.to_improve[newest] = (facts, tries + 1)
                await asyncio.sleep(20)
            return
        headline, highlights = checked
        async with self.sessionmaker() as session, session.begin():
            row = await session.scalar(
                update(InningsSummary)
                .where(
                    InningsSummary.match_id == self.match_id,
                    InningsSummary.loop == newest[0],
                    InningsSummary.innings == newest[1],
                )
                .values(headline=headline, highlights=highlights, source="ai")
                .returning(InningsSummary)
            )
            message = {"type": "innings_summary"} | summary_out(row) if row else None
        if message:
            await publish(self.redis, self.match_id, message)
