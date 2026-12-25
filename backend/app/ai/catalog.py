"""Which AI models we use, how much of each we may use for free, and for which job.

The limits are the ones in our two accounts (23 Dec 2026). Which model fits which job was
measured with scripts/llm_check.py: Groq answers in under a second but allows only 100
requests a day per model. Google's Flash Lite allows 500, but sometimes takes many seconds.
Gemma allows 14,400, but is often overloaded.

So every job has its own list of models, tried from top to bottom, and its own share of each
model's daily limit. A busy chat can never use up the requests that Ask needs.
"""

from dataclasses import dataclass, field
from typing import Any

PROVIDERS = {
    "google": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "groq": "https://api.groq.com/openai/v1/",
}


@dataclass(frozen=True)
class Model:
    id: str
    provider: str
    per_minute: int  # a little below the real limit
    # "Thinking" makes an answer slower, and our jobs are too small to need it
    options: dict[str, Any] = field(default_factory=dict, hash=False)


GEMMA = Model("gemma-4-26b-a4b-it", "google", 28, {"reasoning_effort": "minimal"})
FLASH_LITE_35 = Model("gemini-3.5-flash-lite", "google", 14, {"reasoning_effort": "minimal"})
FLASH_LITE_31 = Model("gemini-3.1-flash-lite", "google", 14, {"reasoning_effort": "minimal"})
GPT_OSS_120B = Model("openai/gpt-oss-120b", "groq", 9, {"reasoning_effort": "low"})
GPT_OSS_20B = Model("openai/gpt-oss-20b", "groq", 9, {"reasoning_effort": "low"})
QWEN = Model("qwen/qwen3.8-27b", "groq", 9, {"reasoning_effort": "none"})


@dataclass(frozen=True)
class Step:
    model: Model
    per_day: int  # this job's share of the model's daily limit
    moments_only: bool = False  # commentary: only for wickets and boundaries


@dataclass(frozen=True)
class Job:
    name: str
    steps: tuple[Step, ...]
    timeout: float  # seconds for one attempt
    deadline: float  # seconds for all attempts together
    # Somebody is waiting: after this many seconds without an answer, the next model is asked
    # as well, and the first answer wins. None: only one model at a time.
    join_after: float | None = None


ASK = Job(
    "ask",
    (Step(GPT_OSS_120B, 95), Step(GPT_OSS_20B, 50), Step(FLASH_LITE_35, 250)),
    timeout=6,
    deadline=9,
    join_after=2.5,
)
MODERATION = Job(
    "moderation",
    (Step(QWEN, 95), Step(GPT_OSS_20B, 45), Step(FLASH_LITE_31, 100)),
    timeout=2.5,
    deadline=2.5,  # the fan is waiting for the message to appear
    join_after=0.6,  # normally the first answer is there after 0.2 to 0.3 seconds
)
SUMMARY = Job(
    "summary",
    (Step(FLASH_LITE_35, 150), Step(FLASH_LITE_31, 50), Step(GEMMA, 200)),
    timeout=20,  # nobody waits: a prepared summary is already on the page
    deadline=45,
)
COMMENTARY = Job(
    "commentary",
    (
        Step(GEMMA, 14000),
        Step(FLASH_LITE_31, 330, moments_only=True),
        Step(FLASH_LITE_35, 80, moments_only=True),
    ),
    timeout=4,
    deadline=7,  # later than this, a line would be about an old ball
)
JOBS = (ASK, MODERATION, SUMMARY, COMMENTARY)
