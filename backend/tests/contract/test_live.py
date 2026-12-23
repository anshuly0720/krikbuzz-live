"""Contract: WS /ws, the live feed and the replay after a reconnect."""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import ClientConnection, connect

from tests.contract.conftest import BASE_URL
from tests.contract.test_feed import wait_for_balls

WS_URL = BASE_URL.replace("http", "ws", 1) + "/ws"


@contextmanager
def open_feed(query: str) -> Iterator[ClientConnection]:
    with connect(f"{WS_URL}?{query}", open_timeout=10) as socket:
        yield socket


def read(socket: ClientConnection) -> dict:
    return json.loads(socket.recv(timeout=6))


def read_balls(socket: ClientConnection, count: int) -> list[dict]:
    balls: list[dict] = []
    while len(balls) < count:
        if (message := read(socket))["type"] == "ball":
            balls.append(message)
    return balls


def without_commentary(balls: list[dict]) -> list[dict]:
    """The line for a ball can arrive a moment later. Everything else is fixed from the start."""
    return [{k: v for k, v in ball.items() if "commentary" not in k} for ball in balls]


def assert_no_gaps(balls: list[dict], first: int) -> None:
    assert [b["seq"] for b in balls] == list(range(first, first + len(balls)))


def test_a_new_fan_gets_the_scorecard_and_then_live_balls(api: httpx.Client) -> None:
    wait_for_balls(api, 0, 1)
    with open_feed("matchId=demo") as socket:
        hello, snapshot = read(socket), read(socket)
        balls = read_balls(socket, 2)
    assert hello["type"] == "hello"
    assert snapshot["type"] == "snapshot"
    assert snapshot["scorecard"]["innings"]
    assert_no_gaps(balls, hello["lastSeq"] + 1)


def test_since_zero_replays_everything_first(api: httpx.Client) -> None:
    stored = wait_for_balls(api, 0, 3)
    with open_feed("matchId=demo&since=0") as socket:
        replayed = read_balls(socket, len(stored))
    if replayed[0]["seq"] == stored[0]["seq"]:  # unless an old match was deleted in between
        # exactly the same balls as GET /balls
        assert without_commentary(replayed) == without_commentary(stored)
    assert_no_gaps(replayed, replayed[0]["seq"])


def test_a_reconnecting_fan_gets_the_missed_balls_and_then_live_ones(api: httpx.Client) -> None:
    last = wait_for_balls(api, 0, 1)[-1]["seq"]
    with open_feed(f"matchId=demo&since={last}") as socket:
        last = read_balls(socket, 1)[-1]["seq"]

    missed = wait_for_balls(api, last, 2)  # the fan is offline for two balls

    with open_feed(f"matchId=demo&since={last}") as socket:
        first_messages = [read(socket) for _ in missed]
        live = read_balls(socket, 2)
    assert first_messages == missed  # nothing else is sent before the missed balls
    assert_no_gaps(first_messages + live, last + 1)


def test_every_instance_sends_the_same_balls(api: httpx.Client) -> None:
    """Two API instances, one match: they get their balls from the same Redis channel."""
    since = max(wait_for_balls(api, 0, 1)[-1]["seq"] - 1, 0)
    feeds: dict[str, list[dict]] = {}
    for _ in range(6):
        with open_feed(f"matchId=demo&since={since}") as socket:
            before_hello = []
            while (message := read(socket))["type"] != "hello":
                before_hello.append(message)
            if message["instance"] not in feeds:
                feeds[message["instance"]] = (before_hello + read_balls(socket, 1))[:2]
    if len(feeds) < 2:
        pytest.skip("only one API instance is running here")
    first, second = map(without_commentary, feeds.values())
    assert first == second


def test_a_ball_reaches_an_open_connection_within_a_second(
    api: httpx.Client, admin: dict[str, str]
) -> None:
    with open_feed("matchId=demo") as socket:
        read_balls(socket, 1)
        asked_at = time.monotonic()
        assert api.post("/api/matches/demo/simulate", headers=admin).status_code == 202
        read_balls(socket, 1)
        assert time.monotonic() - asked_at < 1


@pytest.mark.parametrize(
    ("query", "code"),
    [("matchId=nope", 4404), ("", 4404), ("matchId=demo&since=abc", 4400)],
)
def test_bad_requests_get_a_clear_close_code(query: str, code: int) -> None:
    with open_feed(query) as socket, pytest.raises(ConnectionClosed) as closed:
        read(socket)
    assert closed.value.rcvd.code == code


def test_a_since_from_the_future_still_gets_live_balls(api: httpx.Client) -> None:
    """Happens when our data was reset: the page must not stay silent for ever."""
    newest = wait_for_balls(api, 0, 1)[-1]["seq"]
    with open_feed("matchId=demo&since=999999999") as socket:
        hello = read(socket)
        assert hello["type"] == "hello"
        assert newest <= hello["lastSeq"] < 999999999
        assert_no_gaps(read_balls(socket, 1), hello["lastSeq"] + 1)


def test_the_status_page_counts_viewers(api: httpx.Client) -> None:
    with open_feed("matchId=demo"):
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            if sum(api.get("/api/status").json()["viewers"].values()) >= 1:
                return
            time.sleep(0.5)
    pytest.fail("the viewer was never counted")
