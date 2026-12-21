"""Worker process entry point (placeholder for Day 0).

Why: the ball simulator must run in exactly ONE process, separate from the API
instances. Today it only logs a heartbeat so we can see the container is alive.
Run with: python -m app.worker.main
"""

import asyncio
import logging

from app.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("worker")


async def run() -> None:
    settings = get_settings()
    beat = 0
    while True:
        beat += 1
        log.info("heartbeat #%d (instance=%s)", beat, settings.instance_id)
        await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(run())
