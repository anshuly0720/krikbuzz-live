"""Leader lock: makes sure only one worker bowls.

Why: if two workers ran by mistake, fans would see two different matches mixed
together. The lock is a Redis key that expires after 10 seconds unless its owner
renews it, so a crashed worker can't block the next one for long. As a second
safety net, the primary key (match_id, seq) rejects a duplicate ball.
"""

import asyncio
import socket

from redis.asyncio import Redis

KEY = "lock:simulator"
TTL_MS = 10_000
RENEW_SECONDS = 3

# Check the owner and act in one atomic step, so we never touch someone else's lock
_RENEW = "return redis.call('GET',KEYS[1])==ARGV[1] and redis.call('PEXPIRE',KEYS[1],ARGV[2]) or 0"
_RELEASE = "return redis.call('GET',KEYS[1])==ARGV[1] and redis.call('DEL',KEYS[1]) or 0"


class LeaderLock:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis
        # The container's name survives a crash and restart, so a restarted worker
        # recognises its own lock and carries on at once.
        self.owner = socket.gethostname()

    async def acquire(self) -> None:
        """Wait until this worker is the leader."""
        while not await self._try():
            await asyncio.sleep(1)

    async def _try(self) -> bool:
        if await self.redis.set(KEY, self.owner, nx=True, px=TTL_MS):
            return True
        return await self._renew()

    async def _renew(self) -> bool:
        return bool(await self.redis.eval(_RENEW, 1, KEY, self.owner, TTL_MS))

    async def keep(self) -> None:
        """Renew forever; raise if another worker has taken over."""
        while True:
            await asyncio.sleep(RENEW_SECONDS)
            if not await self._renew():
                raise RuntimeError("lost the simulator lock")

    async def release(self) -> None:
        await self.redis.eval(_RELEASE, 1, KEY, self.owner)
