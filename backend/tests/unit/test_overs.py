"""Which over is open for predictions, which are finished, and what a guess is worth."""

import pytest

from app.cricket.fold import fold
from app.cricket.model import Delivery, load_teams, make_setup
from app.cricket.overs import bucket_of, finished_overs, next_open_over, points_for
from tests.unit.test_fold import ball, one_over

SETUP = make_setup(load_teams()[0].name, 1)  # one over per innings
FIRST = one_over(1, [4, 4, 2, 0, 0, 0])


def test_before_during_and_after_an_innings() -> None:
    assert next_open_over(fold([], SETUP)) == {"innings": 1, "over": 0}
    assert next_open_over(fold(FIRST[:1], SETUP)) == {"innings": 2, "over": 0}
    assert next_open_over(fold(FIRST, SETUP)) == {"innings": 2, "over": 0}
    assert next_open_over(fold(FIRST + one_over(2, [1]), SETUP)) is None


def test_the_over_being_bowled_is_closed() -> None:
    setup = make_setup(load_teams()[0].name, 20)
    assert next_open_over(fold(FIRST[:1], setup)) == {"innings": 1, "over": 1}
    assert next_open_over(fold(FIRST, setup)) == {"innings": 1, "over": 1}  # between two overs


def test_the_edges_of_the_buckets() -> None:
    runs = (0, 5, 6, 10, 11, 36)
    assert [bucket_of(r) for r in runs] == ["0-5", "0-5", "6-10", "6-10", "11+", "11+"]


@pytest.mark.parametrize(
    ("guess", "actual", "points"),
    [
        ("0-5", "0-5", 10), ("0-5", "6-10", 3), ("0-5", "11+", 0),
        ("6-10", "0-5", 3), ("6-10", "6-10", 10), ("6-10", "11+", 3),
        ("11+", "0-5", 0), ("11+", "6-10", 3), ("11+", "11+", 10),
    ],
)  # fmt: skip
def test_points_for_every_guess(guess: str, actual: str, points: int) -> None:
    assert points_for(guess, actual) == points


def test_an_over_is_finished_after_six_legal_balls() -> None:
    setup = make_setup(load_teams()[0].name, 20)
    wide = ball(0, 1, "wide", over=1, number=0)

    def finished(*balls: Delivery) -> dict[int, int]:
        return finished_overs(fold(list(balls), setup).innings[0])

    assert finished(*FIRST[:5]) == {}
    assert finished(*FIRST) == {0: 10}
    # A wide opens the next over without being a legal ball, so that over isn't finished
    assert finished(*FIRST, wide) == {0: 10}


def test_an_over_cut_short_counts_with_its_runs() -> None:
    first, second = fold([*FIRST, *one_over(2, [6, 6])], SETUP).innings  # the target is 11
    assert finished_overs(first) == {0: 10}
    assert finished_overs(second) == {0: 12}
