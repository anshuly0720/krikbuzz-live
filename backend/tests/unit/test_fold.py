"""Scorecard rules, checked against small examples worked out by hand."""

import pytest

from app.cricket.fold import fold, next_pair
from app.cricket.model import Delivery, load_teams, make_setup

MAVERICKS, DYNAMOS = load_teams()
A, B, C = MAVERICKS.players[:3]
BOWLER, OTHER_BOWLER = DYNAMOS.bowlers[:2]


def ball(
    bat: int = 0,
    extras: int = 0,
    kind: str | None = None,
    wicket: dict | None = None,
    *,
    batter: str = A,
    non_striker: str = B,
    bowler: str = BOWLER,
    innings: int = 1,
    over: int = 0,
    number: int = 1,
) -> Delivery:
    legal = kind not in ("wide", "noball")
    return Delivery(
        innings, over, number, batter, non_striker, bowler,
        bat + extras, bat, extras, kind, legal, wicket, None,
    )  # fmt: skip


def innings_after(*balls: Delivery, overs: int = 20):
    return fold(balls, make_setup(MAVERICKS.name, overs)).current


def test_only_legal_balls_count_towards_overs() -> None:
    card = innings_after(ball(1), ball(0, 1, "wide"), ball(0, 1, "noball"), ball(4), ball(0))
    assert card.legal_balls == 3
    assert card.overs == "0.3"
    assert card.runs == 7
    assert card.run_rate == 14.0  # 7 runs * 6 / 3 legal balls


def test_run_rate_is_zero_before_the_first_legal_ball() -> None:
    assert innings_after(ball(0, 1, "wide")).run_rate == 0.0


def test_wide_is_charged_to_the_bowler_and_not_faced_by_the_batter() -> None:
    card = innings_after(ball(0, 2, "wide"))
    assert (card.batters[0].runs, card.batters[0].balls) == (0, 0)
    assert (card.bowlers[0].runs, card.bowlers[0].overs) == (2, "0.0")
    assert card.extras.wide == card.extras.total == 2


def test_no_ball_hit_for_four() -> None:
    card = innings_after(ball(4, 1, "noball"))
    batter = card.batters[0]
    assert (batter.runs, batter.balls, batter.fours, batter.strike_rate) == (4, 1, 1, 400.0)
    assert card.bowlers[0].runs == 5
    assert card.extras.noball == 1
    assert card.legal_balls == 0


@pytest.mark.parametrize("kind", ["bye", "legbye"])
def test_byes_count_for_the_team_only(kind: str) -> None:
    card = innings_after(ball(0, 4, kind))
    assert card.runs == 4
    assert (card.batters[0].runs, card.batters[0].balls, card.batters[0].fours) == (0, 1, 0)
    assert card.bowlers[0].runs == 0
    assert card.legal_balls == 1


def test_run_out_is_not_the_bowlers_wicket() -> None:
    run_out = {"kind": "run out", "playerOut": B, "fielder": "Manav Sethi"}
    card = innings_after(ball(1, wicket=run_out))
    assert (card.wickets, card.runs, card.bowlers[0].wickets) == (1, 1, 0)
    assert card.batters[1].dismissal == "run out (Manav Sethi)"
    assert not card.batters[0].out


def test_dismissals_fall_of_wickets_and_partnerships() -> None:
    caught = {"kind": "caught", "playerOut": A, "fielder": "Karan Bhalla"}
    bowled = {"kind": "bowled", "playerOut": C, "fielder": None}
    card = innings_after(
        ball(4, number=1),
        ball(0, wicket=caught, number=2),
        ball(2, batter=C, number=3),
        ball(0, wicket=bowled, batter=C, number=4),
    )
    assert [b.dismissal for b in card.batters if b.out] == [
        f"c Karan Bhalla b {BOWLER}",
        f"b {BOWLER}",
    ]
    assert card.bowlers[0].wickets == 2
    assert [(f.wicket, f.runs, f.overs) for f in card.fall_of_wickets] == [
        (1, 4, "0.2"),
        (2, 6, "0.4"),
    ]
    assert [(p.runs, p.balls) for p in card.partnerships] == [(4, 2), (2, 2)]


LAST = 6  # the sixth legal ball ends the over
OUT_A = {"kind": "bowled", "playerOut": A, "fielder": None}
OUT_B = {"kind": "run out", "playerOut": B, "fielder": None}


@pytest.mark.parametrize(
    ("delivery", "expected"),
    [
        (ball(0), (A, B)),
        (ball(1), (B, A)),
        (ball(2), (A, B)),
        (ball(3), (B, A)),
        (ball(4), (A, B)),
        (ball(0, 1, "bye"), (B, A)),
        (ball(0, 1, "wide"), (A, B)),  # the penalty run is not run by anyone
        (ball(0, 2, "wide"), (B, A)),  # penalty + one run
        (ball(1, 1, "noball"), (B, A)),
        (ball(0, number=LAST), (B, A)),  # end of the over: swap ends
        (ball(1, number=LAST), (A, B)),  # odd run and end of the over: both swaps
        (ball(0, wicket=OUT_A), (None, B)),
        (ball(0, wicket=OUT_A, number=LAST), (B, None)),
        (ball(1, wicket=OUT_B), (None, A)),
    ],
)
def test_who_faces_the_next_ball(delivery: Delivery, expected: tuple) -> None:
    assert next_pair(delivery) == expected


def one_over(innings: int, runs: list[int]) -> list[Delivery]:
    team = (MAVERICKS if innings == 1 else DYNAMOS).players
    bowler = (DYNAMOS if innings == 1 else MAVERICKS).bowlers[0]
    return [
        ball(r, innings=innings, number=i, batter=team[0], non_striker=team[1], bowler=bowler)
        for i, r in enumerate(runs, start=1)
    ]


def test_target_and_required_rate() -> None:
    card = innings_after(*one_over(1, [4, 4, 2, 0, 0, 0]), *one_over(2, [4, 1, 0]), overs=1)
    assert card.innings == 2
    assert card.target == 11
    assert (card.runs_needed, card.balls_left) == (6, 3)
    assert card.required_run_rate == 12.0


@pytest.mark.parametrize(
    ("chase", "result"),
    [
        ([6, 4, 1], "Desert Dynamos won by 10 wickets"),
        ([4, 4, 0, 0, 0, 0], "Monsoon Mavericks won by 2 runs"),
        ([4, 4, 1, 0, 0, 0], "Monsoon Mavericks won by 1 run"),
        ([4, 6, 0, 0, 0, 0], "Match tied"),
    ],
)
def test_results(chase: list[int], result: str) -> None:
    setup = make_setup(MAVERICKS.name, 1)
    first = one_over(1, [4, 4, 2, 0, 0, 0])
    assert fold(first, setup).result is None
    assert fold(first + one_over(2, chase), setup).result == result


def test_json_is_camel_case() -> None:
    data = innings_after(ball(4)).model_dump(by_alias=True)
    assert data["battingTeam"] == MAVERICKS.name
    assert data["runRate"] == 24.0
    assert data["batters"][0]["strikeRate"] == 400.0
