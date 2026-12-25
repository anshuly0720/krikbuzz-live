"""Worker process: runs the one and only ball simulator.

Why a separate process: there are two API instances, but only one match. The API
instances never create balls; they only pass on what this worker publishes.
Run with: python -m app.worker.main
"""

import asyncio
import logging
import signal

from redis.asyncio import Redis

from app.ai.setup import make_llm
from app.config import get_settings
from app.db import make_engine, make_sessionmaker
from app.push.sender import WicketAlerts
from app.worker.lock import LeaderLock
from app.worker.simulator import MATCH_ID, Simulator
from app.worker.writers import Writers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # one line for every AI request is too much
log = logging.getLogger("worker")


def _stop_signal() -> asyncio.Event:
    """Set when Docker asks us to stop, so we can release the lock and leave cleanly."""
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            asyncio.get_running_loop().add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows: Ctrl+C still works
            pass
    return stop


async def main() -> None:
    settings = get_settings()
    stop = _stop_signal()
    engine = make_engine(settings.database_url)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    lock = LeaderLock(redis)
    sessionmaker = make_sessionmaker(engine)
    llm = make_llm(settings, redis, sessionmaker)
    writers = Writers(MATCH_ID, llm, sessionmaker, redis)
    alerts = WicketAlerts(MATCH_ID, sessionmaker, settings.jwt_secret, settings.push_contact)
    simulator = Simulator(sessionmaker, redis, settings, writers, alerts)

    async def bowl_when_leader() -> None:
        log.info("waiting for the simulator lock")
        await lock.acquire()
        log.info("this worker is the leader")
        await asyncio.gather(
            lock.keep(),
            simulator.listen_for_commands(),
            simulator.run(),
            writers.run(),
            alerts.run(),
        )

    tasks = [asyncio.create_task(bowl_when_leader()), asyncio.create_task(stop.wait())]
    try:
        # Whichever ends first: an error (Docker restarts us) or a request to stop
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()  # re-raises the error, if there was one
        log.info("stopping")
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await lock.release()
        await llm.close()
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
