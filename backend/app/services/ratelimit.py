"""Rate limiting in Redis, shared by both API instances.

Why Redis: requests alternate between api-1 and api-2. A counter kept in one
process would only see half of them, and a fan would get double the limit.

Sliding window: a sorted set holds the time of each recent request. Old entries
are dropped, the rest are counted. The Lua script runs as one atomic step inside
Redis, so two simultaneous requests can't both take the last free slot.
"""

from uuid import uuid4

from redis.asyncio import Redis

# Returns 0 if allowed, otherwise the number of seconds to wait.
_SLIDING_WINDOW = """
local time = redis.call('TIME')
local now = time[1] * 1000 + math.floor(time[2] / 1000)
local limit, window = tonumber(ARGV[1]), tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], 0, now - window)
if redis.call('ZCARD', KEYS[1]) >= limit then
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  return math.max(1, math.ceil((oldest[2] + window - now) / 1000))
end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window)
return 0
"""


async def hit(redis: Redis, key: str, limit: int, window_seconds: int) -> int:
    """Count one request. Returns 0 if it is allowed, else the seconds to wait."""
    wait = await redis.eval(
        _SLIDING_WINDOW, 1, f"rl:{key}", limit, window_seconds * 1000, uuid4().hex
    )
    return int(wait)
