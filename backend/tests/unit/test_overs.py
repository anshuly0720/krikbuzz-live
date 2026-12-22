"""Which over is open for predictions?"""

from app.cricket.fold import fold
from app.cricket.model import load_teams, make_setup
from app.cricket.overs import next_open_over
from tests.unit.test_fold import one_over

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
