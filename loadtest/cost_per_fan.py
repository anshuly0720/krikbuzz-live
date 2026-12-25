"""How much processor time and memory does one more fan cost? For the 100,000 fans estimate.

Needs the local stack. Restart the two instances first: Python keeps memory it once used, so a
second run would find almost nothing.
    docker compose restart api-1 api-2
Then, from backend/:
    uv run python ../loadtest/cost_per_fan.py --fans 1000

ws_fanout.py measures how fast the balls arrive. This one looks at the two API containers
instead: their processor time and memory while fans arrive, and while they only watch.
"""

import argparse
import asyncio
import json
import subprocess
import time
from pathlib import Path

import httpx
from websockets.asyncio.client import connect

REPO = Path(__file__).parent.parent
INSTANCES = ("api-1", "api-2")
TICKS = 100  # Linux counts processor time in hundredths of a second


def read(instance: str, file: str) -> str:
    command = ["docker", "compose", "exec", "-T", instance, "cat", f"/proc/1/{file}"]
    return subprocess.run(command, cwd=REPO, capture_output=True, text=True, check=True).stdout


def usage() -> tuple[float, float]:
    """Seconds of processor time and MB of memory, both instances together."""
    seconds = memory = 0.0
    for instance in INSTANCES:
        fields = read(instance, "stat").split()
        seconds += (int(fields[13]) + int(fields[14])) / TICKS
        memory += int(read(instance, "status").split("VmRSS:")[1].split()[0]) / 1024
    return seconds, memory


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--fans", type=int, default=1000)
    parser.add_argument("--balls", type=int, default=15)
    options = parser.parse_args()
    # Like fans who lost their connection for a moment and missed three balls
    last = httpx.get(f"{options.url}/api/matches/demo").json()["lastSeq"]
    address = f"{options.url.replace('http', 'ws', 1)}/ws?matchId=demo&since={last - 3}"
    balls: list[int] = []  # size of each ball message, as the first fan gets it
    everything = 0  # bytes of all messages for the first fan

    async def fan(number: int) -> None:
        nonlocal everything
        async with connect(address, open_timeout=30, compression=None) as socket:
            async for text in socket:
                if number == 0:
                    everything += len(text)
                    if json.loads(text)["type"] == "ball":
                        balls.append(len(text))

    seconds_empty, memory_before = await asyncio.to_thread(usage)
    fans, began = [], time.time()
    for number in range(options.fans):
        fans.append(asyncio.create_task(fan(number)))
        await asyncio.sleep(1 / 60)
    arrived = time.time()
    seconds_arrived, _ = await asyncio.to_thread(usage)
    await asyncio.sleep(8)

    async def next_ball() -> None:
        now = len(balls)
        while len(balls) == now:
            await asyncio.sleep(0.05)

    await next_ball()
    first, bytes_before, started = len(balls), everything, time.time()
    seconds_before, _ = await asyncio.to_thread(usage)
    while len(balls) < first + options.balls:
        await next_ball()
    seconds, memory = await asyncio.to_thread(usage)
    lost = sum(task.done() for task in fans)
    for task in fans:
        task.cancel()
    await asyncio.gather(*fans, return_exceptions=True)

    thousands = options.fans / 1000
    watching = (seconds - seconds_before) / options.balls  # for each ball
    # While the fans arrived, half of them on average were already watching
    meanwhile = watching * (arrived - began) / 2.5 / 2
    result = {
        "fans": options.fans,
        "fans who lost the connection": lost,
        "seconds": round(time.time() - started),
        "balls": options.balls,
        "processor ms per ball and 1000 fans": round(watching * 1000 / thousands, 1),
        "processor ms per arriving fan": round(
            (seconds_arrived - seconds_empty - meanwhile) * 1000 / options.fans, 1
        ),
        "memory KB per fan": round((memory - memory_before) * 1024 / options.fans, 1),
        "bytes per ball and fan": round((everything - bytes_before) / options.balls),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
