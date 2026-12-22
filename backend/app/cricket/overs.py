"""Rules about whole overs: which over can fans predict right now?"""

from app.cricket.fold import BALLS_PER_OVER, Scorecard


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
