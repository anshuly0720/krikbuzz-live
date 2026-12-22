"""How many fans are watching, over all API instances.

Every instance writes its own number, with the time, into one Redis hash per match.
A number older than 15 seconds comes from an instance that is gone, so it is ignored.
"""

import time

from redis.asyncio import Redis

FRESH_SECONDS = 15


def _key(match_id: str) -> str:
    return f"viewers:{match_id}"


async def report(redis: Redis, match_id: str, instance: str, count: int) -> None:
    await redis.hset(_key(match_id), instance, f"{count} {int(time.time())}")


async def per_instance(redis: Redis, match_id: str) -> dict[str, int]:
    counts = {}
    for instance, value in (await redis.hgetall(_key(match_id))).items():
        count, reported_at = map(int, value.split())
        if time.time() - reported_at <= FRESH_SECONDS:
            counts[instance] = count
    return counts
