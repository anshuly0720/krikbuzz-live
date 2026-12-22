"""The replay promise: every ball after the last one a fan saw, in order, exactly once.

A list plays the part of Postgres, and the tests decide which messages Redis "loses".
"""

import asyncio
import json
import random

import pytest

from app.realtime.connection import QUEUE_SIZE, Connection
from app.realtime.hub import Cursor, Frame, Hub
from app.routers.live import parse_since


def ball(seq: int) -> str:
    return json.dumps({"type": "ball", "seq": seq})


class FakeSocket:
    """Records what a fan receives. Closes when the test says so."""

    def __init__(self) -> None:
        self.received: list[dict] = []
        self.left = asyncio.Event()
        self.stuck = False
        self.close_code: int | None = None

    async def send_text(self, text: str) -> None:
        if self.stuck:
            await asyncio.Event().wait()  # a phone that lost its signal
        await asyncio.sleep(0)
        self.received.append(json.loads(text))

    async def receive(self) -> dict:
        await self.left.wait()
        return {"type": "websocket.disconnect"}

    async def close(self, code: int, reason: str) -> None:
        self.close_code = code

    @property
    def seqs(self) -> list[int]:
        return [m["seq"] for m in self.received if m["type"] == "ball"]


class Match:
    """A match with a hub, where every ball is stored first and then published."""

    def __init__(self) -> None:
        self.stored: list[int] = []
        self.database_down = False
        self.hub = Hub(redis=None, load_balls=self.load, instance="test")

    async def load(self, match_id: str, after: int) -> list[Frame]:
        await asyncio.sleep(0)
        if self.database_down:
            raise ConnectionError("database is down")
        return [(seq, ball(seq)) for seq in self.stored if seq > after]

    def store(self) -> int:
        self.stored.append(len(self.stored) + 1)
        return self.stored[-1]

    async def bowl(self, lost: bool = False) -> None:
        seq = self.store()
        if not lost:
            await self.hub.receive("demo", ball(seq))

    def join(self, since: int) -> tuple[FakeSocket, asyncio.Task]:
        socket = FakeSocket()
        room = self.hub.room("demo", len(self.stored))

        async def opening() -> tuple[list[str], int]:
            missed = await self.load("demo", since)
            return [text for _, text in missed], missed[-1][0] if missed else since

        return socket, asyncio.create_task(Connection(socket).serve(room, opening))


async def settle() -> None:
    for _ in range(200):
        await asyncio.sleep(0)


def test_cursor_lets_each_ball_through_once() -> None:
    cursor = Cursor(5)
    assert [cursor.accept(seq) for seq in (4, 5, 6, 6, 7, None, 7)] == [
        False, False, True, False, True, True, False,
    ]  # fmt: skip


async def test_missed_balls_come_first_then_live_ones() -> None:
    match = Match()
    for _ in range(5):
        await match.bowl()
    socket, task = match.join(since=2)
    await match.bowl()  # bowled while the replay is still being read
    await settle()
    await match.bowl()
    await settle()
    assert socket.seqs == [3, 4, 5, 6, 7]
    socket.left.set()
    await task
    assert match.hub.rooms["demo"].listeners == set()


async def test_a_message_lost_by_redis_is_fetched_from_the_database() -> None:
    match = Match()
    socket, task = match.join(since=0)
    await match.bowl()
    await match.bowl(lost=True)
    await match.bowl()  # the hub sees 1 then 3, and notices the hole
    await match.bowl(lost=True)
    await match.hub.catch_up()  # what happens after a silence or a new subscription
    await settle()
    assert socket.seqs == [1, 2, 3, 4]
    task.cancel()


async def test_a_ball_is_not_skipped_when_the_database_is_down() -> None:
    match = Match()
    socket, task = match.join(since=0)
    await match.bowl()
    await match.bowl(lost=True)
    await settle()
    match.database_down = True
    with pytest.raises(ConnectionError):
        await match.bowl()  # ball 3 must wait, because ball 2 can't be read
    match.database_down = False
    await match.hub.catch_up()
    await settle()
    assert socket.seqs == [1, 2, 3]
    task.cancel()


async def test_a_slow_fan_is_disconnected_and_the_others_are_not() -> None:
    match = Match()
    slow, slow_task = match.join(since=0)
    fast, fast_task = match.join(since=0)
    slow.stuck = True
    for _ in range(QUEUE_SIZE + 5):
        await match.bowl()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
    await settle()
    await asyncio.wait_for(slow_task, 1)
    assert slow.close_code == 4408
    assert fast.seqs == match.stored
    fast_task.cancel()


@pytest.mark.parametrize("seed", range(200))
async def test_nobody_misses_a_ball_whatever_the_timing(seed: int) -> None:
    """Fans join and leave at random moments while Redis loses a third of the messages."""
    rng = random.Random(seed)
    match = Match()
    fans: list[tuple[int, FakeSocket, asyncio.Task]] = []

    async def bowl_and_publish() -> None:
        for _ in range(25):
            seq = match.store()
            for _ in range(rng.randrange(4)):  # the time between storing and publishing
                await asyncio.sleep(0)
            if rng.random() > 0.33:
                await match.hub.receive("demo", ball(seq))
            for _ in range(rng.randrange(6)):
                await asyncio.sleep(0)

    async def join_and_reconnect() -> None:
        for _ in range(8):
            for _ in range(rng.randrange(15)):
                await asyncio.sleep(0)
            since = rng.randint(0, len(match.stored))
            fans.append((since, *match.join(since)))

    await asyncio.gather(bowl_and_publish(), join_and_reconnect())
    await match.hub.catch_up()
    await settle()
    for since, socket, task in fans:
        assert socket.seqs == list(range(since + 1, 26))
        task.cancel()


def test_since_is_read_like_in_the_rest_api() -> None:
    assert parse_since(None) is None
    assert parse_since("") is None
    assert parse_since("12") == 12
    assert parse_since("-3") == 0
    for bad in ("abc", "1.5", "1_000", " 7", "\u0663", "9" * 19, "9" * 40):
        with pytest.raises(ValueError):
            parse_since(bad)
