"""Kills one part of the system after the other while 50 fans watch and 20 others guess. Then
it checks that nobody missed a ball and that every guess has the right points.

Why: "no ball is ever lost" and "the points are always right" are easy to claim. This test
tries to prove the opposite. It stops containers, so it only works on a local copy, never on
the live site. Run it in backend/ (about 5 minutes):
    uv run python ../loadtest/chaos.py
"""

import asyncio
import json
import os
import random
import subprocess
import time
from collections import Counter
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import websockets

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080")
LIVE_FEED = BASE_URL.replace("http", "ws", 1) + "/ws?matchId=demo"
MATCH = "/api/matches/demo"
ROOT = Path(__file__).parents[1]
FANS, GUESSERS = 50, 20
BUCKETS = ["0-5", "6-10", "11+"]

Over = tuple[int, int, int]  # match number, innings, over


def compose(*args: str) -> str:
    done = subprocess.run(["docker", "compose", *args], cwd=ROOT, capture_output=True, text=True)
    return done.stdout


def kill(*services: str) -> list[tuple[str, ...] | float]:
    """Pull the plug, wait a second, plug it in again."""
    start = ("up", "-d", "--no-deps", *services)
    return [("kill", "-s", "KILL", *services), 1, start]


def freeze(service: str, seconds: float) -> list[tuple[str, ...] | float]:
    return [("pause", service), seconds, ("unpause", service)]


DISASTERS: dict[str, list[tuple[str, ...] | float]] = {
    "kill one API": kill("api-1"),
    "kill the worker": kill("worker"),
    "kill both APIs at once": kill("api-1", "api-2"),
    "kill Redis, all its data is gone": kill("redis"),
    "empty Redis while it runs": [("exec", "-T", "redis", "redis-cli", "FLUSHALL")],
    "freeze Redis for 6 seconds": freeze("redis", 6),
    "kill Postgres": kill("postgres"),
    "freeze Postgres for 6 seconds": freeze("postgres", 6),
    "freeze one API for 15 seconds": freeze("api-2", 15),
    "restart the web server": [("restart", "caddy")],
    "kill everything at once": [
        ("kill", "-s", "KILL", "worker", "api-1", "api-2", "redis", "postgres"),
        2,
        ("up", "-d", "--no-deps", "postgres", "redis"),
        3,
        ("up", "-d", "--no-deps", "api-1", "api-2", "worker"),
    ],
}


class Fan:
    """Watches like the website does: remembers the last ball, and asks for what came after."""

    def __init__(self, balls: dict[int, dict[str, Any]]) -> None:
        self.balls = balls  # every ball that any fan has seen, by its number
        self.seen: list[int] = []
        self.reconnects = 0

    async def watch(self) -> None:
        while True:
            since = f"&since={self.seen[-1]}" if self.seen else ""
            with suppress(OSError, TimeoutError, websockets.WebSocketException):
                async with websockets.connect(LIVE_FEED + since, open_timeout=8) as feed:
                    while True:
                        message = json.loads(await asyncio.wait_for(feed.recv(), 12))
                        if message["type"] == "ball":
                            self.seen.append(message["seq"])
                            self.balls[message["seq"]] = message
            self.reconnects += 1
            await asyncio.sleep(random.uniform(0.2, 1.5))


async def guess_every_over(api: httpx.AsyncClient, confirmed: dict[tuple[int, Over], str]) -> None:
    """Notes every guess that the server confirmed. Those must never get lost."""
    body = {"email": f"{uuid4().hex}@krik.test", "password": "secret123", "name": "Chaos"}
    account = (await api.post("/api/auth/signup", json=body)).json()
    headers = {"Authorization": f"Bearer {account['token']}"}
    while True:
        with suppress(httpx.HTTPError, KeyError, TypeError, ValueError):  # something is down
            window = (await api.get(MATCH)).json()["predictionWindow"]
            guess = window | {"bucket": random.choice(BUCKETS)}
            reply = await api.post(f"{MATCH}/predictions", json=guess, headers=headers)
            if reply.status_code == 201:
                saved = reply.json()["prediction"]
                over = (saved["loop"], saved["innings"], saved["over"])
                confirmed[account["user"]["id"], over] = saved["bucket"]
        await asyncio.sleep(random.uniform(0.5, 2))


async def go_through(name: str, steps: list[tuple[str, ...] | float], balls: dict) -> None:
    before, started = max(balls), time.monotonic()
    for step in steps:
        if isinstance(step, tuple):
            await asyncio.to_thread(compose, *step)
        else:
            await asyncio.sleep(step)
    while max(balls) <= before + 1:
        if time.monotonic() - started > 60:
            raise SystemExit(f"{name}: no new ball for a minute")
        await asyncio.sleep(0.25)
    print(f"{name:34} new balls again after {time.monotonic() - started:4.1f} s", flush=True)


def points_for(guess: str, runs: int) -> int:
    """The rule from the brief, written down a second time: 10 for the range, 3 for the next."""
    right = 0 if runs <= 5 else 1 if runs <= 10 else 2
    return {0: 10, 1: 3}.get(abs(BUCKETS.index(guess) - right), 0)


def stored_guesses() -> dict[tuple[int, Over], tuple[str, int | None]]:
    query = "select user_id, loop, innings, over, bucket, points from predictions"
    login = ("-U", os.environ.get("POSTGRES_USER", "krik"), "-d", "krikbuzz")
    rows = compose("exec", "-T", "postgres", "psql", *login, "-qAtF|", "-c", query).split()
    found = {}
    for user, loop, innings, over, bucket, points in (row.split("|") for row in rows):
        key = (int(user), (int(loop), int(innings), int(over)))
        found[key] = (bucket, int(points) if points else None)
    return found


async def main() -> None:
    balls: dict[int, dict[str, Any]] = {}
    confirmed: dict[tuple[int, Over], str] = {}
    fans = [Fan(balls) for _ in range(FANS)]
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=8) as api:
        tasks = [asyncio.create_task(fan.watch()) for fan in fans]
        tasks += [asyncio.create_task(guess_every_over(api, confirmed)) for _ in range(GUESSERS)]
        await asyncio.sleep(10)
        for name, steps in DISASTERS.items():
            await go_through(name, steps, balls)
            await asyncio.sleep(15)
        await asyncio.sleep(10)
        last = max(balls)
        await asyncio.sleep(3)
        for task in tasks:
            task.cancel()

    first = max(fan.seen[0] for fan in fans)
    everything = list(range(first, last + 1))
    complete = sum([s for s in fan.seen if first <= s <= last] == everything for fan in fans)

    runs: Counter[Over] = Counter()
    for ball in balls.values():
        runs[ball["loop"], ball["innings"], ball["over"]] += ball["runs"]
    start = balls[min(balls)]
    del runs[start["loop"], start["innings"], start["over"]]  # we came in the middle of it

    stored = stored_guesses()
    lost = [key for key, bucket in confirmed.items() if stored.get(key, ("",))[0] != bucket]
    scored = {key: stored[key] for key in confirmed if key in stored and key[1] in runs}
    scored = {key: guess for key, guess in scored.items() if guess[1] is not None}
    wrong = [
        key for key, (bucket, got) in scored.items() if got != points_for(bucket, runs[key[1]])
    ]

    report = {
        "when": f"{datetime.now():%Y-%m-%d %H:%M}",
        "disasters": len(DISASTERS),
        "fans": FANS,
        "reconnects": sum(fan.reconnects for fan in fans),
        "balls": len(everything),
        "fans with every ball, once and in order": complete,
        "confirmed guesses": len(confirmed),
        "guesses lost": len(lost),
        "scored guesses checked": len(scored),
        "with wrong points": len(wrong),
        "passed": complete == FANS and not lost and not wrong and bool(scored),
    }
    print(json.dumps(report, indent=2))
    file = ROOT / "loadtest" / "results" / f"{datetime.now():%Y-%m-%d_%H%M}_chaos.json"
    file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"saved {file}")


if __name__ == "__main__":
    asyncio.run(main())
