"""Commentary and innings summaries: nothing that didn't happen may be printed."""

from dataclasses import replace

import pytest

from app.ai.commentary import check_line, facts_for_ai, lines_in, prepared_line
from app.ai.fake import FakeLlm
from app.ai.summary import check_summary, prepared_summary, summary_facts
from app.cricket.model import Delivery, make_setup
from tests.unit.helpers import play

SIX = Delivery(
    innings=1, over=4, ball=3, batter="Karan Bhalla", non_striker="Reyansh Dutta",
    bowler="Dev Malhotra", runs=6, bat_runs=6, extras=0, extras_type=None, is_legal=True,
    wicket=None, shot="launched over long-on",
)  # fmt: skip
DOT = replace(SIX, runs=0, bat_runs=0, shot="beaten outside off stump")
CAUGHT = replace(
    DOT, shot="skied to long-on",
    wicket={"kind": "caught", "playerOut": "Karan Bhalla", "fielder": "Rohan Bose"},
)  # fmt: skip
FOUR_BYES = replace(DOT, runs=4, extras=4, extras_type="bye", shot=None)
ONE_LEG_BYE = replace(DOT, runs=1, extras=1, extras_type="legbye", shot=None)


@pytest.mark.parametrize("seed", range(20))
def test_prepared_lines_always_pass_our_own_check(seed: int) -> None:
    for seq, ball in enumerate(play(seed)[1]):
        line = prepared_line(ball, seq)
        assert check_line(line, ball), line


@pytest.mark.parametrize(
    ("ball", "line"),
    [
        (SIX, "Karan Bhalla launches it over long-on for a massive six!"),
        (SIX, "That's gone all the way! Bhalla picks Malhotra's length early."),
        (DOT, "Malhotra beats the bat, lovely bowling."),
        (CAUGHT, "Up in the air, and Rohan Bose takes the catch. Bhalla has to go!"),
        (FOUR_BYES, "Nobody lays a hand on it, and away it goes for four byes."),
        (ONE_LEG_BYE, "Off the pad of Bhalla, and they run a leg bye."),
    ],
)
def test_true_lines_pass(ball: Delivery, line: str) -> None:
    assert check_line(line, ball)


@pytest.mark.parametrize(
    ("ball", "line"),
    [
        (SIX, "Another six for Karan Bhalla!"),
        (SIX, "Bhalla brings up his fifty with a six!"),
        (SIX, "Bhalla takes them to 145 with that six!"),
        (SIX, "Bhalla hits it for four!"),
        (SIX, "Bhalla smashes it like Dhoni!"),
        (SIX, "Arjun Rao launches it for six!"),  # plays in this match, but not on this ball
        (DOT, "Bhalla is dropped at slip!"),
        (DOT, "Bhalla is caught!"),
        (DOT, "Bhalla finds the boundary!"),
        (CAUGHT, "What a catch, he has to go!"),  # who?
        (CAUGHT, "Bhalla is trapped lbw by Malhotra!"),
        (FOUR_BYES, "Past Bhalla, past the keeper, and they sneak a bye."),
        (ONE_LEG_BYE, "Off the pad of Bhalla, and away for leg byes."),
        (ONE_LEG_BYE, "Off the pad of Bhalla, all the way to the rope!"),
        (SIX, ""),
        (SIX, None),
        (SIX, "Six! " * 60),
    ],
)
def test_invented_lines_are_refused(ball: Delivery, line: str | None) -> None:
    assert not check_line(line, ball)


@pytest.mark.parametrize("lines", [None, 5, True, "text", {"seq": 1, "text": "x"}, [5, None, []]])
def test_a_reply_without_usable_lines_is_no_problem(lines: object) -> None:
    assert lines_in({"lines": lines}) == {}


def test_only_real_lines_are_taken_from_a_reply() -> None:
    lines = [{"seq": 1, "text": "Four!"}, {"seq": "2", "text": "x"}, {"text": "y"}, {"seq": 3}]
    assert lines_in({"lines": lines}) == {1: "Four!", 3: None}


def test_the_number_of_byes_is_right() -> None:
    """The live site once said "they sneak a bye" for a ball that went to the boundary."""
    for ball, what in ((FOUR_BYES, "four byes, all the way to the rope"), (ONE_LEG_BYE, "one leg")):
        assert facts_for_ai(ball, 1)["what"].startswith(what)
    for seq in range(3):
        assert "four byes" in prepared_line(FOUR_BYES, seq).lower()
        assert "leg bye" in prepared_line(ONE_LEG_BYE, seq).lower()


def test_the_ai_is_never_told_the_score() -> None:
    for seq, ball in enumerate(play(3)[1]):
        facts = facts_for_ai(ball, seq)
        assert set(facts) <= {"seq", "bowler", "batter", "what", "how", "out", "fielder"}


@pytest.mark.parametrize("overs", [1, 2, 20])
def test_prepared_summaries_pass_the_same_check_as_the_ai(overs: int) -> None:
    for seed in range(12):
        card, _ = play(seed, setup=make_setup("Monsoon Mavericks", overs))
        for innings, result in zip(card.innings, (None, card.result), strict=True):
            headline, highlights = prepared_summary(innings, result)
            reply = {"headline": headline, "highlights": highlights}
            facts = summary_facts(innings, result)
            assert check_summary(reply, facts) == (headline, highlights), (reply, facts)


def test_a_summary_with_a_wrong_number_or_shape_is_refused() -> None:
    innings = play(5)[0].innings[0]
    facts = summary_facts(innings, None)
    headline, highlights = prepared_summary(innings, None)
    assert check_summary({"headline": headline, "highlights": highlights[:2]}, facts) is None
    assert check_summary({"headline": headline, "highlights": "abc"}, facts) is None
    assert check_summary({"headline": 5, "highlights": highlights}, facts) is None
    wrong = [*highlights[:2], "Sethi hit 77 sixes."]
    assert check_summary({"headline": headline, "highlights": wrong}, facts) is None
    assert check_summary({}, facts) is None


def test_who_won_is_never_left_to_the_ai() -> None:
    """The live site once said "finished their innings at 195/9", but not who had won."""
    card, _ = play(5)
    first, second = card.innings
    facts = summary_facts(second, card.result)
    ours, highlights = prepared_summary(second, card.result)
    assert card.result and card.result in ours
    for headline in (f"{second.batting_team} finish on {second.runs}", "We all win!", None, 5):
        reply = {"headline": headline, "highlights": highlights}
        assert check_summary(reply, facts) == (ours, highlights)

    team = first.batting_team
    for claim in (
        f"{team} won it",
        f"{team} beat them",
        "A match-winning stand",
        "They lost to us",
    ):
        reply = {"headline": ours, "highlights": [*highlights[:2], claim]}
        assert check_summary(reply, facts) is None, claim
    # Nobody has won after the first innings
    headline, highlights = prepared_summary(first, None)
    reply = {"headline": f"{team} win with {first.runs}", "highlights": highlights}
    assert check_summary(reply, summary_facts(first, None)) is None
    assert check_summary(reply | {"headline": headline}, summary_facts(first, None))


async def test_the_stand_in_ai_writes_lines_that_pass() -> None:
    from json import dumps

    from app.ai.catalog import COMMENTARY

    balls = play(11)[1]
    reply = await FakeLlm().ask(
        COMMENTARY, "", dumps([facts_for_ai(b, i) for i, b in enumerate(balls)])
    )
    assert all(check_line(line["text"], balls[line["seq"]]) for line in reply["lines"])
