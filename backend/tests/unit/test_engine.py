"""The simulator must always produce a legal match, whatever the dice say."""

import random

import pytest

from app.cricket.engine import EVENTS, next_delivery
from app.cricket.fold import Scorecard, fold, next_pair
from app.cricket.model import Delivery, load_teams, make_setup


def play(seed: int, overs: int = 20) -> tuple[list[Delivery], Scorecard]:
    """Simulate one complete match."""
    first, second = load_teams()
    setup = make_setup(random.Random(seed).choice([first, second]).name, overs)
    rng = random.Random(seed)
    balls: list[Delivery] = []
    card = fold(balls, setup)
    while not card.result:
        balls.append(next_delivery(card, setup, rng))
        card = fold(balls, setup)
    return balls, card


@pytest.mark.parametrize(("seed", "overs"), [(1, 20), (2, 20), (3, 20), (4, 2), (5, 3), (6, 1)])
def test_a_simulated_match_follows_the_rules(seed: int, overs: int) -> None:
    balls, card = play(seed, overs)
    assert card.result
    assert len(card.innings) == 2

    for innings in card.innings:
        mine = [b for b in balls if b.innings == innings.innings]
        assert innings.runs == sum(b.runs for b in mine)
        assert innings.runs == sum(b.runs for b in innings.batters) + innings.extras.total
        assert innings.runs == sum(o.runs for o in innings.over_summaries)
        assert innings.runs == sum(p.runs for p in innings.partnerships)
        assert innings.legal_balls <= overs * 6
        assert innings.wickets <= 10
        assert innings.complete

        # Bowlers: at most a fifth of the overs each, never two overs in a row
        over_bowlers = {b.over: b.bowler for b in mine}
        assert all(over_bowlers[b.over] == b.bowler for b in mine)
        order = [over_bowlers[o] for o in sorted(over_bowlers)]
        assert all(a != b for a, b in zip(order, order[1:], strict=False))
        assert max(order.count(name) for name in order) <= -(-overs // 5)

        # Batters: strike rotates correctly and nobody bats again after getting out
        out: set[str] = set()
        legal = 0
        for previous, ball in zip([None, *mine], mine, strict=False):
            legal += ball.is_legal
            assert {ball.batter, ball.non_striker}.isdisjoint(out)
            assert (ball.over, ball.ball) == ((legal - ball.is_legal) // 6, _in_over(legal, ball))
            if previous:
                striker, non_striker = next_pair(previous)
                assert ball.batter == (striker or ball.batter)
                assert ball.non_striker == (non_striker or ball.non_striker)
            if ball.wicket:
                out.add(ball.wicket["playerOut"])


def _in_over(legal: int, ball: Delivery) -> int:
    return (legal - ball.is_legal) % 6 + ball.is_legal


def test_same_seed_gives_the_same_match() -> None:
    assert play(7, overs=3)[0] == play(7, overs=3)[0]


def test_scoring_is_realistic_and_every_bucket_happens() -> None:
    overs = [o.runs for seed in range(8) for i in play(seed)[1].innings for o in i.over_summaries]
    assert 7 <= sum(overs) / len(overs) <= 10
    assert any(runs <= 5 for runs in overs)
    assert any(6 <= runs <= 10 for runs in overs)
    assert any(runs >= 11 for runs in overs)


@pytest.mark.parametrize("event", EVENTS)
def test_an_admin_can_force_an_event(event: str) -> None:
    first, _ = load_teams()
    setup = make_setup(first.name, 20)
    ball = next_delivery(fold([], setup), setup, random.Random(1), force=event)
    happened = {
        "four": ball.bat_runs == 4,
        "six": ball.bat_runs == 6,
        "wicket": ball.wicket is not None,
        "wide": ball.extras_type == "wide",
        "noball": ball.extras_type == "noball",
    }
    assert happened[event]
