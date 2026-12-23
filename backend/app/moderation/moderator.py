"""Decides whether a chat message may be shown. Checks run in order; the first "no" wins.

First the word list (local.py), which is instant. Then the AI (ai.py), for what words alone
don't show.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.moderation.local import find_abuse


@dataclass(frozen=True)
class Blocked:
    reason: str  # abuse | hate | threat | ...
    source: str  # local | llm


class Check(Protocol):
    async def __call__(self, text: str) -> Blocked | None: ...


async def word_list(text: str) -> Blocked | None:
    reason = find_abuse(text)
    return Blocked(reason, "local") if reason else None


class Moderator:
    def __init__(self, checks: Sequence[Check]) -> None:
        self.checks = checks

    async def check(self, text: str) -> Blocked | None:
        for check in self.checks:
            if blocked := await check(text):
                return blocked
        return None
