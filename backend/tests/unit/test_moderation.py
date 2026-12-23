"""The chat's word filter: tricks don't help, and normal cricket talk gets through."""

import time

import pytest

from app.ai.llm import AiUnavailable
from app.moderation.ai import ai_check
from app.moderation.local import find_abuse
from app.moderation.moderator import Blocked, Moderator, word_list

BLOCKED = {
    "abuse": [
        "fuck off", "FUCK YOU", "f u c k you", "f.u.c.k", "fuuuuck this", "f**k you", "f*ck",
        "sh1t", "$hit umpire", "b!tch", "a$$hole", "asshole!", "f\u200bu\u200bck", "fúck",
        "you are such an idiot", "You stupid clown", "teri maa ki", "M@d@rch0d",
        "chutiya umpire", "bhosdike", "तू चूतिया है",
    ],
    "threat": [
        "I will kill you", "kill yourself", "KYS", "jaan se maar dunga", "go die",
    ],
}  # fmt: skip

ALLOWED = [
    "What a shot!", "That was a killer yorker", "kill the run rate", "pure class",
    "Scunthorpe United", "beaten outside off", "Dickson bowls next", "cocktail party",
    "that bouncer hit him on the head", "out for a duck", "4 4 6 6 1 0 W", "5* out of 5",
    "Aaaaand he's gone!", "die hard fan", "you cannot be serious", "you are right, stupid shot",
    "therapist", "grape juice", "Hello *** friends", "bhai kya shot tha", "maar diya chhakka",
    "जान लगा दी", "I'm dying of tension", "\U0001f525\U0001f525\U0001f3cf",
]  # fmt: skip


@pytest.mark.parametrize(
    ("reason", "text"), [(reason, text) for reason, texts in BLOCKED.items() for text in texts]
)
def test_abuse_is_found_in_spite_of_tricks(reason: str, text: str) -> None:
    assert find_abuse(text) == reason


@pytest.mark.parametrize("text", ALLOWED)
def test_normal_cricket_talk_gets_through(text: str) -> None:
    assert find_abuse(text) is None


@pytest.mark.parametrize("text", ["f" + "*" * 279, "f*u*c*k*" * 35, "a " * 140, "you " * 70])
def test_no_message_can_keep_the_filter_busy(text: str) -> None:
    started = time.perf_counter()
    find_abuse(text)
    assert time.perf_counter() - started < 0.05


class Robot:
    """An AI that always gives the same reply, or none."""

    def __init__(self, reply: dict | None) -> None:
        self.reply, self.asked = reply, []

    async def ask(self, job, system: str, user: str) -> dict:
        self.asked.append(user)
        if self.reply is None:
            raise AiUnavailable
        return self.reply


async def verdict(reply: dict | None, text: str) -> tuple[Blocked | None, int]:
    robot = Robot(reply)
    return await Moderator([word_list, ai_check(robot)]).check(text), len(robot.asked)


async def test_the_ai_blocks_what_the_word_list_misses() -> None:
    no = {"allowed": False, "category": "hate"}
    assert await verdict(no, "nobody wants your kind here") == (Blocked("hate", "llm"), 1)


async def test_the_ai_is_not_asked_about_clear_cases() -> None:
    assert await verdict({"allowed": True}, "fuck off") == (Blocked("abuse", "local"), 0)
    assert await verdict({"allowed": False}, "4 6 4 \U0001f525") == (None, 0)


@pytest.mark.parametrize("reply", [None, {}, {"allowed": "no"}, {"allowed": True}])
async def test_without_a_clear_no_the_message_goes_through(reply: dict | None) -> None:
    assert (await verdict(reply, "What a shot!"))[0] is None


async def test_an_unknown_reason_is_never_shown() -> None:
    reply = {"allowed": False, "category": "<script>"}
    assert (await verdict(reply, "something rude"))[0] == Blocked("abuse", "llm")
