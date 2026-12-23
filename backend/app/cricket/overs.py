"""Rules about whole overs: which one can be predicted, which are finished, and the points."""

from app.cricket.fold import BALLS_PER_OVER, InningsCard, Scorecard

BUCKETS = ("0-5", "6-10", "11+")  # runs in an over, in order
EXACT_POINTS = 10
NEXT_TO_IT_POINTS = 3


def bucket_of(runs: int) -> str:
    return "0-5" if runs <= 5 else "6-10" if runs <= 10 else "11+"


def points_for(guess: str, actual: str) -> int:
    """10 for the right range, 3 for the range next to it, otherwise 0."""
    distance = abs(BUCKETS.index(guess) - BUCKETS.index(actual))
    return {0: EXACT_POINTS, 1: NEXT_TO_IT_POINTS}.get(distance, 0)


def next_open_over(scorecard: Scorecard) -> dict[str, int] | None:
    """The first over that hasn't started, as {"innings", "over"}; None if there isn't one."""
    if scorecard.result:
        return None
    card = scorecard.current
    over = card.legal_balls // BALLS_PER_OVER
    if card.over_summaries and card.over_summaries[-1].over == over:
        over += 1  # this over is already being bowled
    if over < card.max_balls // BALLS_PER_OVER:
        return {"innings": card.innings, "over": over}
    return {"innings": 2, "over": 0} if card.innings == 1 else None


def finished_overs(card: InningsCard) -> dict[int, int]:
    """Over number -> runs, for every over that is complete.

    Runs include extras, as on the scoreboard. If the innings ends in the middle of an over
    (all out, or the target is reached), that over counts with the runs it has.
    """
    complete = card.legal_balls // BALLS_PER_OVER
    return {o.over: o.runs for o in card.over_summaries if card.complete or o.over < complete}
