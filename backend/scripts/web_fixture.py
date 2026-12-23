"""Writes simulated matches to web/tests/fixtures/matches.json.

Why: the website works out the scorecard from the balls in TypeScript (so it stays right
between two server messages, and offline). Its tests compare the result with these
scorecards, made by our Python rules, so the two versions can never disagree.
Run it again after changing the scoring rules:  uv run python -m scripts.web_fixture
"""

import json
import random
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.cricket.engine import next_delivery
from app.cricket.fold import fold
from app.cricket.model import load_teams, make_setup
from app.cricket.overs import next_open_over
from app.models import Ball
from app.realtime.messages import ball_message

FILE = Path(__file__).parents[2] / "web" / "tests" / "fixtures" / "matches.json"
SEEDS = (1, 16, 17, 50)  # together: every extra, every dismissal, a tie, wins by runs and wickets
OVERS = 3
EVERY = 6  # compare the scorecard after every 6th ball, and at the end


def _match(seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    first = load_teams()[seed % 2]
    setup = make_setup(first.name, OVERS)
    balls, messages, cards = [], [], {}
    card = fold(balls, setup)
    open_overs = [next_open_over(card)]  # which over fans can predict, after each ball
    while not card.result:
        cards[len(balls)] = card.model_dump(by_alias=True)
        for _ in range(EVERY):
            delivery = next_delivery(card, setup, rng, None)
            balls.append(delivery)
            card = fold(balls, setup)
            ball = Ball(
                **asdict(delivery),
                match_id="demo",
                seq=len(balls),
                loop=1,
                score=card.innings[delivery.innings - 1].score(),
                created_at=datetime(2026, 12, 22, tzinfo=UTC),
            )
            messages.append(ball_message(ball))
            open_overs.append(next_open_over(card))
            if card.result:
                break
    cards[len(balls)] = card.model_dump(by_alias=True)
    teams = {"battingFirst": first.name, "battingSecond": setup.batting_second.name}
    return {
        "seed": seed,
        "setup": teams | {"overs": OVERS},
        "balls": messages,
        "cards": cards,
        "openOvers": open_overs,
    }


def build() -> str:
    return json.dumps([_match(seed) for seed in SEEDS], separators=(",", ":")) + "\n"


if __name__ == "__main__":
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(build(), encoding="utf-8", newline="\n")
    print(f"wrote {FILE}")
