"""How many fans are watching, over all API instances.

Every instance writes its own number, with the time, into one Redis hash per match.
A number older than 15 seconds comes from an instance that is gone, so it is ignored.
"""

import time
from contextlib import suppress

from redis.asyncio import Redis
from redis.exceptions import RedisError

FRESH_SECONDS = 15


def _key(match_id: str) -> str:
    return f"viewers:{match_id}"


def _polling_key(match_id: str) -> str:
    return f"polling:{match_id}"


async def report(redis: Redis, match_id: str, instance: str, count: int) -> None:
    await redis.hset(_key(match_id), instance, f"{count} {int(time.time())}")


async def per_instance(redis: Redis, match_id: str) -> dict[str, int]:
    counts = {}
    for instance, value in (await redis.hgetall(_key(match_id))).items():
        count, reported_at = map(int, value.split())
        if time.time() - reported_at <= FRESH_SECONDS:
            counts[instance] = count
    return counts


async def note_polling(redis: Redis, match_id: str) -> None:
    """A browser that can't open a WebSocket asks for new balls every few seconds."""
    with suppress(RedisError):  # the balls come from Postgres, so they don't need Redis
        await redis.set(_polling_key(match_id), 1, ex=FRESH_SECONDS)


async def anyone_watching(redis: Redis, match_id: str) -> bool:
    if sum((await per_instance(redis, match_id)).values()) > 0:
        return True
    return bool(await redis.exists(_polling_key(match_id)))
