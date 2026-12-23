"""Stands in for the AI in tests and CI (FAKE_LLM=1): no key, no network, same answers always."""

import json
from typing import Any

from app.ai.catalog import ASK, COMMENTARY, MODERATION, Job, Step
from app.ai.llm import AiUnavailable


class FakeLlm:
    async def close(self) -> None:
        pass

    def ready(self, job: Job, moment: bool = True) -> list[Step]:
        return list(job.steps)

    async def ask(self, job: Job, system: str, user: str, moment: bool = True) -> dict[str, Any]:
        if job is COMMENTARY:
            balls = json.loads(user)
            return {"lines": [{"seq": b["seq"], "text": _line(b)} for b in balls]}
        if job is MODERATION:
            allowed = "nobody wants your kind" not in user
            return {"allowed": allowed, "category": "ok" if allowed else "hate"}
        if job is ASK:
            question = user.rpartition("QUESTION:")[2]
            if "999" in question:  # an AI that falls for the trick: our check has to catch it
                return {"answerable": True, "answer": "The score is 999 for 1."}
            return {"answerable": False, "answer": ""}
        raise AiUnavailable(job.name)


def _line(ball: dict[str, Any]) -> str:
    return f"{ball['bowler']} runs in, and what a moment for {ball.get('out') or ball['batter']}!"
