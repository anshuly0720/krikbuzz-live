"""Passes live messages from Redis to every fan connected to THIS API instance.

Each instance has one Hub with one Redis subscription, however many fans it has.
The worker's message is forwarded as it is, so a ball is turned into JSON once,
not once per fan.

The promise to a fan: every ball after the last one you saw, in order, each
exactly once. It holds because of two rules:
1. A ball is saved in Postgres BEFORE it is published (see worker/simulator.py).
2. A fan joins the live queue BEFORE the missed balls are read from Postgres (see
   realtime/connection.py). A ball that lands in between arrives twice, never
   zero times, and Cursor drops the second copy.

Redis pub/sub forgets a message if we are disconnected at that moment. So the hub
remembers the last ball it passed on, and reads anything missing from Postgres.
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Protocol

from redis.asyncio import Redis

from app.realtime import viewers
from app.realtime.messages import encode, match_channel

log = logging.getLogger("uvicorn.error")

# A message ready to send, and its seq if it is a ball (None for chat, commentary, ...)
Frame = tuple[int | None, str]
LoadBalls = Callable[[str, int], Awaitable[list[Frame]]]

SILENCE_SECONDS = 5  # no message for this long: ask Postgres whether we missed something
VIEWERS_SECONDS = 5


@dataclass
class Cursor:
    """The last ball that was passed on. Lets every ball through once, in order."""

    seq: int

    def accept(self, seq: int | None) -> bool:
        if seq is None:
            return True  # not a ball
        if seq <= self.seq:
            return False  # already passed on
        self.seq = seq
        return True


class Listener(Protocol):
    def offer(self, frame: Frame) -> None: ...


@dataclass
class Room:
    """The fans of one match on this instance."""

    cursor: Cursor
    viewers: int = 0  # on all instances together
    listeners: set[Listener] = field(default_factory=set)

    def broadcast(self, frame: Frame) -> None:
        for listener in self.listeners:
            listener.offer(frame)


class Hub:
    def __init__(self, redis: Redis, load_balls: LoadBalls, instance: str) -> None:
        self.redis = redis
        self.load_balls = load_balls
        self.instance = instance
        self.rooms: dict[str, Room] = {}

    def room(self, match_id: str, last_seq: int) -> Room:
        """The room for a match. `last_seq` (from Postgres) only matters the first time:
        from then on the hub passes on every ball after it."""
        return self.rooms.setdefault(match_id, Room(Cursor(last_seq)))

    # ---- live messages -----------------------------------------------------------

    async def listen(self) -> None:
        """Runs as long as the API does. Any error: wait a second and subscribe again."""
        while True:
            try:
                async with self.redis.pubsub() as pubsub:
                    await pubsub.psubscribe(match_channel("*"))
                    while True:
                        message = await pubsub.get_message(timeout=SILENCE_SECONDS)
                        if message and message["type"] == "pmessage":
                            match_id = message["channel"].removeprefix(match_channel(""))
                            await self.receive(match_id, message["data"])
                        else:
                            # Silence, or Redis has just confirmed a (re)subscription.
                            # Either way we may have missed balls.
                            await self.catch_up()
            except Exception as error:
                log.warning("live feed interrupted, retrying: %r", error)
                await asyncio.sleep(1)

    async def receive(self, match_id: str, text: str) -> None:
        room = self.rooms.get(match_id)
        if room is None:
            return  # nobody here has opened this match yet
        seq = json.loads(text).get("seq")
        if seq is not None and seq > room.cursor.seq + 1:
            await self._send_missing(match_id, room)  # includes this ball: it is saved already
        elif room.cursor.accept(seq):
            room.broadcast((seq, text))

    async def catch_up(self) -> None:
        for match_id, room in list(self.rooms.items()):
            await self._send_missing(match_id, room)

    async def _send_missing(self, match_id: str, room: Room) -> None:
        # If this fails, the cursor hasn't moved, so the next attempt finds the same balls
        for frame in await self.load_balls(match_id, room.cursor.seq):
            if room.cursor.accept(frame[0]):
                room.broadcast(frame)

    # ---- viewer count ------------------------------------------------------------

    async def count_viewers(self) -> None:
        """Every few seconds, tell the fans how many people are watching.

        Browsers can't see WebSocket pings, so this message is also their sign that the
        connection still works while no balls are bowled.
        """
        while True:
            for match_id, room in list(self.rooms.items()):
                try:
                    await viewers.report(self.redis, match_id, self.instance, len(room.listeners))
                    per_instance = await viewers.per_instance(self.redis, match_id)
                    room.viewers = sum(per_instance.values())
                except Exception as error:
                    log.warning("could not count viewers: %r", error)
                room.broadcast((None, encode({"type": "viewers", "count": room.viewers})))
            await asyncio.sleep(VIEWERS_SECONDS)
