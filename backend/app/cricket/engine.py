"""The ball simulator: decides what happens on the next ball.

Why a pure function: next_delivery() needs only the scorecard so far, the teams
and a random generator. It remembers nothing between calls, so after a restart
the worker rebuilds the scorecard from the database and simply carries on.
"""

import random

from app.cricket.fold import BALLS_PER_OVER, InningsCard, Scorecard
from app.cricket.model import Delivery, MatchSetup, Team

# How likely each outcome is. Tuned for about 8-9 runs an over.
WEIGHTS = {
    "dot": 34,
    "one": 34,
    "two": 7,
    "three": 0.5,
    "four": 12,
    "six": 6,
    "wicket": 5,
    "wide": 3,
    "noball": 0.6,
    "bye": 0.6,
    "legbye": 1.3,
}
EVENTS = ("four", "six", "wicket", "wide", "noball")  # what an admin may force

BAT_RUNS = {"dot": 0, "one": 1, "two": 2, "three": 3, "four": 4, "six": 6}
SHOTS = {
    0: ["defended back to the bowler", "beaten outside off stump", "driven straight to cover"],
    1: ["pushed to long-on", "worked to midwicket", "dabbed to deep third", "steered to point"],
    2: ["clipped wide of deep square leg", "placed into the gap at long-off"],
    3: ["driven into the gap at extra cover"],
    4: ["pulled to deep midwicket", "driven through extra cover", "cut past point"],
    6: ["launched over long-on", "slog-swept over deep midwicket", "lofted over long-off"],
}
CATCHES = ["skied to long-on", "edged to the keeper", "chipped to midwicket", "sliced to point"]


def _pick(rng: random.Random, weights: dict) -> object:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def _batters(card: InningsCard, team: Team) -> tuple[str, str]:
    """The two batters for the next ball, sending in the next player where one is needed."""
    waiting = [p for p in team.players if all(p != line.name for line in card.batters)]
    striker = card.striker or waiting.pop(0)
    return striker, card.non_striker or waiting.pop(0)


def _bowler(card: InningsCard, team: Team, setup: MatchSetup, rng: random.Random) -> str:
    """Same bowler until the over ends; then anyone with overs left except the last bowler.

    With six bowlers there is always at least one such player.
    """
    over = card.legal_balls // BALLS_PER_OVER
    if card.over_summaries and card.over_summaries[-1].over == over:
        return card.bowler
    max_overs = -(-setup.overs // 5)  # a fifth of the innings, rounded up: 4 in a T20
    bowled = {line.name: line.legal_balls // BALLS_PER_OVER for line in card.bowlers}
    return rng.choice(
        [b for b in team.bowlers if b != card.bowler and bowled.get(b, 0) < max_overs]
    )


def _wicket(
    rng: random.Random, fielding: Team, bowler: str, batter: str, non_striker: str
) -> dict[str, str | None]:
    kind = _pick(rng, {"caught": 55, "bowled": 20, "lbw": 12, "run out": 8, "stumped": 5})
    player_out, fielder = batter, None
    if kind == "stumped":
        fielder = fielding.keeper
    elif kind == "caught":
        fielder = rng.choice([p for p in fielding.players if p != bowler])
    elif kind == "run out":
        fielder = rng.choice(fielding.players)
        player_out = rng.choice([batter, non_striker])
    return {"kind": kind, "playerOut": player_out, "fielder": fielder}


def next_delivery(
    scorecard: Scorecard, setup: MatchSetup, rng: random.Random, force: str | None = None
) -> Delivery:
    """Bowl one ball. `force` makes the outcome one of EVENTS (admin demo control)."""
    if scorecard.result:
        raise ValueError("the match is over")
    card = scorecard.current
    fielding = setup.bowling(card.innings)
    batter, non_striker = _batters(card, setup.batting(card.innings))
    bowler = _bowler(card, fielding, setup, rng)

    outcome = force or _pick(rng, WEIGHTS)
    bat_runs = BAT_RUNS.get(outcome, 0)
    extras, extras_type, wicket, shot = 0, None, None, None

    if outcome == "wide":
        extras, extras_type = _pick(rng, {1: 90, 2: 5, 5: 5}), "wide"
    elif outcome == "noball":
        extras, extras_type = 1, "noball"
        bat_runs = _pick(rng, {0: 50, 1: 25, 4: 15, 6: 10})
    elif outcome in ("bye", "legbye"):
        extras, extras_type = _pick(rng, {1: 80, 2: 10, 4: 10}), outcome
    elif outcome == "wicket":
        wicket = _wicket(rng, fielding, bowler, batter, non_striker)
        if wicket["kind"] == "run out":
            bat_runs = _pick(rng, {0: 60, 1: 40})  # completed before the run-out

    # The match stops at the winning run: later runs on the same ball don't count
    needed = card.runs_needed
    if needed is not None:
        if extras_type in ("wide", "noball") and needed == 1:
            extras, bat_runs = 1, 0
        elif bat_runs in (2, 3):
            bat_runs = min(bat_runs, needed)
        elif wicket and bat_runs >= needed:
            bat_runs = 0

    if wicket is None and extras_type in (None, "noball"):
        shot = rng.choice(SHOTS[bat_runs])
    elif wicket and wicket["kind"] == "caught":
        shot = rng.choice(CATCHES)
        if "keeper" in shot:
            wicket["fielder"] = fielding.keeper

    is_legal = extras_type not in ("wide", "noball")
    return Delivery(
        innings=card.innings,
        over=card.legal_balls // BALLS_PER_OVER,
        ball=card.legal_balls % BALLS_PER_OVER + is_legal,
        batter=batter,
        non_striker=non_striker,
        bowler=bowler,
        runs=bat_runs + extras,
        bat_runs=bat_runs,
        extras=extras,
        extras_type=extras_type,
        is_legal=is_legal,
        wicket=wicket,
        shot=shot,
    )
