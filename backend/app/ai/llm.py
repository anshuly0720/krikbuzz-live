"""Asks an AI model a question and gets JSON back, whatever goes wrong on the way.

For every request we walk down the job's list of models (see catalog.py). A model is skipped
if its daily share is used up or if it failed a moment ago. Where a fan is waiting, the next
model joins in when the first one is slow. If no model is left, the caller gets AiUnavailable
and uses its own fallback, so no feature ever depends on the AI.

Both providers understand the same request format (OpenAI's), so one small client is enough.
"""

import asyncio
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

import httpx
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.catalog import PROVIDERS, Job, Step
from app.models import LlmCall

log = logging.getLogger("uvicorn.error")

FIRST_PAUSE, LONGEST_PAUSE = 30, 600  # seconds a failing model is left alone
DAY_USED_UP_PAUSE = 600
# The provider didn't like this one request (or the model wrote broken JSON). The next model
# gets its chance, but nobody is paused: otherwise one odd question would stop Ask for all fans.
BAD_REQUEST = (400, 413, 422)


class AiUnavailable(Exception):
    """No model could answer. Expected from time to time, never an error page."""


class Budget(Protocol):
    async def take(self, job: Job, step: Step) -> float:
        """Count one request. Returns 0 if it is allowed, else the seconds to wait."""
        ...


class RedisBudget:
    """Counts requests per model and minute, and per model, job and day, for all processes."""

    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def take(self, job: Job, step: Step) -> float:
        now = time.time()
        minute = f"ai:minute:{step.model.id}:{int(now // 60)}"
        day = f"ai:day:{time.strftime('%Y-%m-%d', time.gmtime(now))}:{step.model.id}:{job.name}"
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.incr(minute).expire(minute, 120).incr(day).expire(day, 2 * 86400)
            this_minute, _, today, _ = await pipe.execute()
        if today > step.per_day:
            return DAY_USED_UP_PAUSE
        if this_minute > step.model.per_minute:
            return 60 - now % 60
        return 0


LogCall = Callable[[LlmCall], Awaitable[None]]


def log_to_database(sessionmaker: async_sessionmaker[AsyncSession]) -> LogCall:
    async def save(call: LlmCall) -> None:
        try:
            async with sessionmaker() as session, session.begin():
                session.add(call)
        except Exception as error:  # a missing log line must never cost a fan the answer
            log.warning("could not log an AI request: %r", error)

    return save


def read_json(text: str) -> dict[str, Any] | None:
    """The JSON object in an answer. Some models wrap it in ``` or add a sentence before it."""
    found = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        value = json.loads(found.group()) if found else None
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


class Llm:
    def __init__(
        self,
        keys: dict[str, str],
        budget: Budget,
        save_call: LogCall,
        transport: httpx.AsyncBaseTransport | None = None,  # tests put a fake network here
    ) -> None:
        self.budget = budget
        self.save_call = save_call
        self.clients = {
            provider: httpx.AsyncClient(
                base_url=PROVIDERS[provider],
                headers={"Authorization": f"Bearer {key}"},
                transport=transport,
            )
            for provider, key in keys.items()
            if key
        }
        self.failures: dict[tuple[str, str], int] = {}
        self.paused_until: dict[tuple[str, str], float] = {}
        self.calls: set[asyncio.Task[dict[str, Any] | None]] = set()  # still running

    async def close(self) -> None:
        for call in self.calls:
            call.cancel()
        for client in self.clients.values():
            await client.aclose()

    def ready(self, job: Job, moment: bool = True) -> list[Step]:
        """The models we could ask right now, best first."""
        now = time.monotonic()
        return [
            step
            for step in job.steps
            if step.model.provider in self.clients
            and self.paused_until.get((job.name, step.model.id), 0) <= now
            and (moment or not step.moments_only)
        ]

    async def ask(self, job: Job, system: str, user: str, moment: bool = True) -> dict[str, Any]:
        """The first answer wins."""
        deadline = time.monotonic() + job.deadline
        models = self.ready(job, moment)
        running: set[asyncio.Task[dict[str, Any] | None]] = set()
        while models or running:
            left = deadline - time.monotonic()
            if left < 0.2:
                break
            if models:
                step = models.pop(0)
                if not await self._may_ask(job, step):
                    continue
                running.add(self._start(job, step, system, user, min(job.timeout, left)))
            # Every call ends by itself, because it has its own time limit. So we only stop
            # waiting early if another model can join in.
            done, running = await asyncio.wait(
                running,
                timeout=job.join_after if models else None,
                return_when=asyncio.FIRST_COMPLETED,
            )
            for call in done:
                if (answer := call.result()) is not None:
                    return answer
        raise AiUnavailable(job.name)

    async def _may_ask(self, job: Job, step: Step) -> bool:
        """Counts the request. A model whose share is used up is paused until it has more."""
        try:
            wait = await self.budget.take(job, step)
        except RedisError as error:
            raise AiUnavailable("can't count the requests") from error
        if wait:
            self._pause(job, step, wait)
        return not wait

    def _start(self, *arguments: Any) -> asyncio.Task[dict[str, Any] | None]:
        """A call that comes second runs on to its end, so it is logged like all the others."""
        call = asyncio.create_task(self._call(*arguments))
        self.calls.add(call)  # asyncio itself doesn't hold on to a task
        call.add_done_callback(self.calls.discard)
        return call

    def _pause(self, job: Job, step: Step, seconds: float) -> None:
        self.paused_until[job.name, step.model.id] = time.monotonic() + seconds

    async def _call(
        self, job: Job, step: Step, system: str, user: str, timeout: float
    ) -> dict[str, Any] | None:
        model, usage, answer, retry_after = step.model, {}, None, 0.0
        body = {
            "model": model.id,
            "temperature": 0.7 if job.name == "commentary" else 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        started = time.perf_counter()
        try:
            async with asyncio.timeout(timeout):
                response = await self.clients[model.provider].post(
                    "chat/completions", json=body | model.options, timeout=None
                )
            if response.status_code == 200:
                data = response.json()
                usage = data["usage"] if isinstance(data.get("usage"), dict) else {}
                answer = read_json(data["choices"][0]["message"].get("content") or "")
                outcome = "ok" if answer is not None else "rejected"
            elif response.status_code in BAD_REQUEST:
                outcome = "rejected"
                log.warning("AI %s: %s refused a request", job.name, model.id)
            else:
                outcome = "error"
                retry_after = _seconds(response.headers.get("retry-after"))
                log.warning("AI %s: %s answered %s", job.name, model.id, response.status_code)
        except TimeoutError:
            outcome = "timeout"
        except Exception as error:  # no connection, or an answer that makes no sense
            outcome = "error"
            log.warning("AI %s: %s failed: %s", job.name, model.id, type(error).__name__)

        key = (job.name, model.id)
        if outcome in ("ok", "rejected"):
            self.failures.pop(key, None)
        elif retry_after:
            # "You asked too much, come back in 7 seconds": then it is fine again
            self._pause(job, step, min(retry_after, LONGEST_PAUSE))
        elif outcome == "timeout" and job.join_after:
            pass  # It was only slow, and the next model has joined in. So it may try again
        else:
            # Leave it alone for a while, and longer each time: asking an overloaded model
            # again and again only costs time that the next model could use
            self.failures[key] = self.failures.get(key, 0) + 1
            pause = FIRST_PAUSE * 2 ** (self.failures[key] - 1)
            self._pause(job, step, min(pause, LONGEST_PAUSE))

        await self.save_call(
            LlmCall(
                provider=model.provider,
                model=model.id,
                purpose=job.name,
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                latency_ms=round((time.perf_counter() - started) * 1000),
                outcome=outcome,
            )
        )
        return answer


def _seconds(retry_after: str | None) -> float:
    try:
        return float(retry_after or 0)
    except ValueError:  # it can also be a date
        return 0.0
