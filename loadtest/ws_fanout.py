"""Load test for the live feed: many fans on one match, some of them reconnecting.

Run from backend/ (it uses the same Python packages):
    uv run python ../loadtest/ws_fanout.py --url https://krikbuzz-live.duckdns.org --clients 50

What it measures, for every live ball and every fan:
- delay:  from the server's timestamp on the ball until the fan has it. The clocks of
          the two machines differ, so the difference is measured first and taken out.
- spread: from the first fan who has the ball until the last one.
Halfway, a part of the fans disconnects for a few seconds and comes back with `since`.
Meanwhile a plain request is sent four times a second. If a ball is late and that request
is slow too, the network or the whole server stalled; if not, the live feed did.
It fails (exit code 1) if a ball is missing, doubled or out of order, or if 95% of
the balls don't arrive within a second.
"""

import argparse
import asyncio
import json
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import httpx
from websockets.asyncio.client import connect

RESULTS = Path(__file__).parent / "results"


class Fan:
    def __init__(self, since: int) -> None:
        self.first = since + 1
        self.seqs: list[int] = []
        self.live: list[tuple[int, float, int]] = []  # (seq, arrived, server timestamp)
        self.instances: list[str] = []
        self.replayed = 0  # balls bowled while the fan was away
        self.errors: list[str] = []

    async def watch(self, url: str, until: float) -> None:
        since = self.seqs[-1] if self.seqs else self.first - 1
        replaying = True
        try:
            address = f"{url}/ws?matchId=demo&since={since}"
            async with connect(address, open_timeout=20, compression=None) as socket:
                while (left := until - time.time()) > 0:
                    try:
                        text = await asyncio.wait_for(socket.recv(), left)
                    except TimeoutError:
                        break
                    arrived = time.time()
                    message = json.loads(text)
                    if message["type"] == "hello":
                        self.instances.append(message["instance"])
                        replaying = False
                    elif message["type"] == "ball":
                        self.seqs.append(message["seq"])
                        if replaying:
                            self.replayed += 1
                        else:
                            self.live.append((message["seq"], arrived, message["ts"]))
        except Exception as error:
            self.errors.append(repr(error)[:120])

    async def run(self, url: str, start: float, seconds: float, away: float, wait: float) -> None:
        end = start + seconds
        await asyncio.sleep(wait)
        if away:
            await self.watch(url, start + seconds / 2)
            await asyncio.sleep(away)
        await self.watch(url, end)


async def measure_clock(api: httpx.AsyncClient) -> tuple[float, float]:
    """The fastest of 15 requests: its round trip, and server clock minus our clock (seconds)."""
    samples = []
    for _ in range(15):
        before = time.time()
        server = (await api.get("/api/status")).json()["time"] / 1000
        after = time.time()
        samples.append((after - before, server - (before + after) / 2))
    return min(samples)


async def ping(api: httpx.AsyncClient, until: float) -> list[tuple[float, float]]:
    """(start, end) of a plain request, over and over."""
    times = []
    while time.time() < until:
        before = time.time()
        try:
            await api.get("/api/health")
        except httpx.HTTPError:
            pass  # it counts as slow
        times.append((before, time.time()))
        await asyncio.sleep(0.25)
    return times


def percentile(values: list[float], percent: int) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, len(ordered) * percent // 100)]


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--clients", type=int, default=50)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--reconnect", type=int, default=20, help="percent of the fans")
    parser.add_argument("--away", type=float, default=6, help="seconds they are gone")
    parser.add_argument("--ramp", type=float, default=0, help="seconds in which the fans arrive")
    parser.add_argument("--save", action="store_true", help="add the result to loadtest/results/")
    args = parser.parse_args()
    url = args.url.rstrip("/")

    fans: list[Fan] = []
    leavers = args.clients * args.reconnect // 100
    print(f"{args.clients} fans on {url} for {args.seconds} s, {leavers} of them reconnect ...")
    async with httpx.AsyncClient(base_url=url, timeout=20) as api:
        _, difference = await measure_clock(api)
        since = (await api.get("/api/matches")).json()["matches"][0]["lastSeq"]
        start = time.time()
        runs = []
        for i in range(args.clients):
            fan = Fan(since)
            fans.append(fan)
            away = args.away if i < leavers else 0
            wait = args.ramp * i / args.clients
            runs.append(fan.run(url.replace("http", "ws", 1), start, args.seconds, away, wait))
        pings, *_ = await asyncio.gather(ping(api, start + args.seconds), *runs)

    delays, arrivals, sent = [], defaultdict(list), {}
    missing = doubled = disorder = 0
    newest = max((fan.seqs[-1] for fan in fans if fan.seqs), default=since)
    for fan in fans:
        # The very last ball may still have been on its way when we stopped
        expected = set(range(fan.first, newest))
        missing += len(expected - set(fan.seqs))
        doubled += len(fan.seqs) - len(set(fan.seqs))
        disorder += fan.seqs != sorted(fan.seqs)
        for seq, arrived, ts in fan.live:
            delays.append((arrived + difference - ts / 1000) * 1000)
            arrivals[seq].append(arrived)
            sent[seq] = ts / 1000 - difference  # on our clock
    spreads = [(max(a) - min(a)) * 1000 for a in arrivals.values() if len(a) > 1]
    errors = Counter(error for fan in fans for error in fan.errors)
    if not delays:
        print("no balls arrived", dict(errors))
        return 1

    round_trips = [(end - begin) * 1000 for begin, end in pings]
    late = []  # balls that took over half a second for at least half of the fans
    for seq, times in sorted(arrivals.items()):
        arrived = statistics.median(times)
        if arrived - sent[seq] > 0.5:
            meanwhile = [e - b for b, e in pings if b < arrived and e > sent[seq]]
            late.append(
                {
                    "seq": seq,
                    "delay ms": round((arrived - sent[seq]) * 1000),
                    "slowest plain request meanwhile ms": round(max(meanwhile, default=0) * 1000),
                }
            )

    p95 = percentile(delays, 95)
    ok = not (missing or doubled or disorder or errors) and p95 < 1000
    result = {
        "when": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "url": url,
        "fans": args.clients,
        "balls": len(arrivals),
        "messages": len(delays),
        "delay ms": {
            "median": round(statistics.median(delays)),
            "p95": round(p95),
            "p99": round(percentile(delays, 99)),
            "max": round(max(delays)),
        },
        "spread ms": {
            "median": round(statistics.median(spreads or [0])),
            "max": round(max(spreads or [0])),
        },
        "plain request ms": {
            "median": round(statistics.median(round_trips)),
            "max": round(max(round_trips)),
        },
        "late balls": late,
        "missing": missing,
        "doubled": doubled,
        "fans with wrong order": disorder,
        "reconnected": sum(len(fan.instances) > 1 for fan in fans),
        "balls replayed to them": sum(fan.replayed for fan in fans if len(fan.instances) > 1),
        "connections per instance": dict(Counter(i for fan in fans for i in fan.instances)),
        "errors": dict(errors),
        "passed": ok,
    }
    print(json.dumps(result, indent=2))
    if args.save:
        RESULTS.mkdir(exist_ok=True)
        name = f"{datetime.now():%Y-%m-%d_%H%M}_{args.clients}-fans.json"
        (RESULTS / name).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print("saved to loadtest/results/" + name)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
