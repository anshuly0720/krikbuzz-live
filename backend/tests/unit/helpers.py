"""Simulated matches for the tests, the same every time."""

import random

from app.cricket.engine import next_delivery
from app.cricket.fold import Scorecard, fold
from app.cricket.model import Delivery, MatchSetup, make_setup

SETUP = make_setup("Desert Dynamos", 20)


def play(
    seed: int, balls: int = 10_000, setup: MatchSetup = SETUP
) -> tuple[Scorecard, list[Delivery]]:
    """The match with this seed, stopped after so many balls (or at its end)."""
    rng = random.Random(seed)
    bowled: list[Delivery] = []
    card = fold(bowled, setup)
    while not card.result and len(bowled) < balls:
        bowled.append(next_delivery(card, setup, rng))
        card = fold(bowled, setup)
    return card, bowled
