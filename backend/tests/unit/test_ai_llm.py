"""The AI client: whatever a provider does, we get JSON or AiUnavailable, and quickly."""

import asyncio
import json
from collections import Counter
from collections.abc import Callable
from dataclasses import replace

import httpx
import pytest

from app.ai.catalog import ASK, COMMENTARY, JOBS, MODERATION, Job, Step
from app.ai.llm import AiUnavailable, Llm, read_json
from app.models import LlmCall

KEYS = {"google": "google-secret", "groq": "groq-secret"}
FIRST, SECOND = (step.model.id for step in ASK.steps[:2])


class NoLimit:
    async def take(self, job: Job, step: Step) -> float:
        return 0


def reply(content: str) -> httpx.Response:
    body = {"choices": [{"message": {"content": content}}], "usage": {"completion_tokens": 5}}
    return httpx.Response(200, json=body)


class Setup:
    """An Llm whose network is a Python function: model id -> response."""

    def __init__(self, answer: Callable[[str], httpx.Response], keys=KEYS, budget=None) -> None:
        self.asked: list[str] = []
        self.logged: list[LlmCall] = []

        async def network(request: httpx.Request) -> httpx.Response:
            model = json.loads(request.content)["model"]
            self.asked.append(model)
            result = answer(model)
            return await result if asyncio.iscoroutine(result) else result

        async def save(call: LlmCall) -> None:
            self.logged.append(call)

        self.llm = Llm(keys, budget or NoLimit(), save, httpx.MockTransport(network))


async def test_the_first_model_answers() -> None:
    setup = Setup(lambda model: reply('{"answerable": true}'))
    assert await setup.llm.ask(ASK, "rules", "question") == {"answerable": True}
    assert setup.asked == [FIRST]
    assert (setup.logged[0].outcome, setup.logged[0].purpose) == ("ok", "ask")


@pytest.mark.parametrize("status", [401, 404, 429, 500, 503])
async def test_an_error_moves_on_to_the_next_model(status: int) -> None:
    setup = Setup(lambda m: httpx.Response(status) if m == FIRST else reply('{"ok": 1}'))
    assert await setup.llm.ask(ASK, "", "") == {"ok": 1}
    assert setup.asked == [FIRST, SECOND]
    # The one that failed is left alone for a while
    await setup.llm.ask(ASK, "", "")
    assert setup.asked == [FIRST, SECOND, SECOND]


NONSENSE = [
    [],
    [{"error": {"code": 503}}],
    None,
    5,
    "hello",
    {},
    {"choices": None},
    {"choices": [None]},
    {"choices": [{"message": None}]},
    {"choices": [{"message": "text"}]},
    {"choices": [{"message": {"content": 5}}]},
]


@pytest.mark.parametrize("body", NONSENSE)
async def test_nonsense_moves_on_to_the_next_model(body: object) -> None:
    setup = Setup(lambda m: httpx.Response(200, json=body) if m == FIRST else reply('{"ok": 1}'))
    assert await setup.llm.ask(ASK, "", "") == {"ok": 1}
    assert setup.asked == [FIRST, SECOND]


async def test_a_good_answer_counts_even_if_the_numbers_beside_it_are_odd() -> None:
    odd = {"choices": [{"message": {"content": '{"ok": 1}'}}], "usage": [1]}
    setup = Setup(lambda model: httpx.Response(200, json=odd))
    assert await setup.llm.ask(ASK, "", "") == {"ok": 1}
    assert (setup.asked, setup.logged[0].outcome) == ([FIRST], "ok")


async def test_one_odd_question_does_not_pause_the_model_for_everybody() -> None:
    setup = Setup(lambda m: httpx.Response(400) if m == FIRST else reply('{"ok": 1}'))
    assert await setup.llm.ask(ASK, "", "odd question") == {"ok": 1}
    await setup.llm.ask(ASK, "", "normal question")
    assert setup.asked == [FIRST, SECOND, FIRST, SECOND]


async def test_no_network_moves_on_too() -> None:
    def answer(model: str) -> httpx.Response:
        if model == FIRST:
            raise httpx.ConnectError("no route")
        return reply('{"ok": 1}')

    assert await Setup(answer).llm.ask(ASK, "", "") == {"ok": 1}


async def test_an_answer_without_json_moves_on() -> None:
    setup = Setup(lambda m: reply("Sorry, I can't." if m == FIRST else '{"ok": 1}'))
    assert await setup.llm.ask(ASK, "", "") == {"ok": 1}
    assert [call.outcome for call in setup.logged] == ["rejected", "ok"]


async def test_a_slow_model_is_given_up_in_time() -> None:
    async def never() -> httpx.Response:
        await asyncio.sleep(60)
        raise AssertionError

    setup = Setup(lambda model: never())
    started = asyncio.get_running_loop().time()
    with pytest.raises(AiUnavailable):
        await setup.llm.ask(MODERATION, "", "hello")
    assert asyncio.get_running_loop().time() - started < MODERATION.deadline + 0.3
    assert setup.logged[0].outcome == "timeout"


# The same rules as for chat messages, only faster
QUICK = replace(MODERATION, timeout=0.5, deadline=0.5, join_after=0.05)
CHAT_FIRST, CHAT_SECOND, CHAT_THIRD = (step.model.id for step in MODERATION.steps)


async def after(seconds: float, content: str) -> httpx.Response:
    await asyncio.sleep(seconds)
    return reply(content)


async def test_the_next_model_joins_in_when_the_first_is_slow() -> None:
    setup = Setup(lambda m: after(0.3, '{"n": 1}') if m == CHAT_FIRST else reply('{"n": 2}'))
    started = asyncio.get_running_loop().time()
    assert await setup.llm.ask(QUICK, "", "") == {"n": 2}
    assert asyncio.get_running_loop().time() - started < 0.2
    assert setup.asked == [CHAT_FIRST, CHAT_SECOND]
    # The slow one runs on to its end. It is logged, and it was only slow, so it isn't paused
    await asyncio.wait(set(setup.llm.calls))
    assert [call.model for call in setup.logged] == [CHAT_SECOND, CHAT_FIRST]
    assert [call.outcome for call in setup.logged] == ["ok", "ok"]
    assert setup.llm.paused_until == {}


async def test_the_first_model_can_still_win() -> None:
    slow = {CHAT_FIRST: (0.1, '{"n": 1}'), CHAT_SECOND: (0.4, '{"n": 2}')}
    setup = Setup(lambda model: after(*slow[model]))
    assert await setup.llm.ask(QUICK, "", "") == {"n": 1}
    assert setup.asked == [CHAT_FIRST, CHAT_SECOND]


async def test_an_error_does_not_wait_for_the_next_model_to_join() -> None:
    setup = Setup(lambda m: httpx.Response(503) if m == CHAT_FIRST else reply('{"n": 2}'))
    slow_to_join = replace(QUICK, join_after=0.4)
    started = asyncio.get_running_loop().time()
    assert await setup.llm.ask(slow_to_join, "", "") == {"n": 2}
    assert asyncio.get_running_loop().time() - started < 0.2


async def test_without_joining_in_only_one_model_works_at_a_time() -> None:
    at_work, most = 0, 0

    async def busy() -> httpx.Response:
        nonlocal at_work, most
        at_work += 1
        most = max(most, at_work)
        await asyncio.sleep(0.05)
        at_work -= 1
        return httpx.Response(503)

    setup = Setup(lambda model: busy())
    with pytest.raises(AiUnavailable):
        await setup.llm.ask(replace(QUICK, join_after=None), "", "")
    assert (setup.asked, most) == ([CHAT_FIRST, CHAT_SECOND, CHAT_THIRD], 1)


async def test_being_slow_pauses_a_model_only_if_no_other_joins_in() -> None:
    for job, paused_afterwards in ((QUICK, 0), (replace(QUICK, join_after=None), 1)):
        setup = Setup(lambda model: after(60, "{}"))
        with pytest.raises(AiUnavailable):
            await setup.llm.ask(job, "", "")
        assert {call.outcome for call in setup.logged} == {"timeout"}
        assert len(setup.llm.paused_until) == paused_afterwards


async def test_closing_ends_the_calls_that_still_run() -> None:
    setup = Setup(lambda m: after(60, "{}") if m == CHAT_FIRST else reply('{"n": 2}'))
    await setup.llm.ask(QUICK, "", "")
    (slow_call,) = setup.llm.calls
    await setup.llm.close()
    await asyncio.wait({slow_call})
    assert slow_call.cancelled()


async def test_a_failing_model_is_paused_longer_each_time() -> None:
    setup = Setup(lambda model: httpx.Response(503))
    key, now = (ASK.name, FIRST), asyncio.get_running_loop().time()
    pauses = []
    for _ in range(7):
        setup.llm.paused_until.clear()
        with pytest.raises(AiUnavailable):
            await setup.llm.ask(ASK, "", "")
        pauses.append(round(setup.llm.paused_until[key] - now))
    assert pauses == [30, 60, 120, 240, 480, 600, 600]


async def test_retry_after_is_respected() -> None:
    setup = Setup(lambda model: httpx.Response(429, headers={"retry-after": "300"}))
    with pytest.raises(AiUnavailable):
        await setup.llm.ask(ASK, "", "")
    left = setup.llm.paused_until[ASK.name, FIRST] - asyncio.get_running_loop().time()
    assert 290 < left <= 300
    assert setup.llm.failures == {}  # being busy is not a failure, so the next pause is no longer


async def test_a_model_without_budget_is_skipped() -> None:
    class FirstIsUsedUp:
        async def take(self, job: Job, step: Step) -> float:
            return 600 if step.model.id == FIRST else 0

    setup = Setup(lambda model: reply('{"ok": 1}'), budget=FirstIsUsedUp())
    await setup.llm.ask(ASK, "", "")
    await setup.llm.ask(ASK, "", "")
    assert setup.asked == [SECOND, SECOND]


async def test_without_keys_the_ai_is_unavailable() -> None:
    setup = Setup(lambda model: reply("{}"), keys={"google": "", "groq": ""})
    with pytest.raises(AiUnavailable):
        await setup.llm.ask(ASK, "", "")
    assert setup.asked == []


async def test_scarce_models_only_write_about_moments() -> None:
    llm = Setup(lambda model: reply("{}")).llm
    assert len(llm.ready(COMMENTARY, moment=True)) == 3
    assert [step.model.id for step in llm.ready(COMMENTARY, moment=False)] == ["gemma-4-26b-a4b-it"]


def test_the_shares_stay_below_the_free_limits() -> None:
    limits = {"gemma-4-26b-a4b-it": 14400, "gemini-3.5-flash-lite": 500}
    limits |= {"gemini-3.1-flash-lite": 500, "openai/gpt-oss-120b": 100}
    limits |= {"openai/gpt-oss-20b": 100, "qwen/qwen3.8-27b": 100}
    planned: Counter[str] = Counter()
    for job in JOBS:
        for step in job.steps:
            planned[step.model.id] += step.per_day
    assert planned.keys() == limits.keys()
    assert all(planned[model] < limits[model] for model in limits)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"a": 1}', {"a": 1}),
        ('```json\n{"a": 1}\n```', {"a": 1}),
        ('Let me think. {"a": {"b": 2}} Done.', {"a": {"b": 2}}),
        ("no json", None),
        ("{broken", None),
        ("{broken}", None),
        ("[1, 2]", None),
        ("", None),
    ],
)
def test_reading_json(text: str, expected: dict | None) -> None:
    assert read_json(text) == expected
