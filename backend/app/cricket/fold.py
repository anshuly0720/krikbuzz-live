"""fold(): turns a list of balls into the full scorecard.

Why: the balls are the only stored truth. Everything else (score, run rate,
batting and bowling figures) is calculated from them here, in one pure function
with no database or network. The simulator, the API, "Ask the match" and the
innings summary all call it, so they can never disagree with each other.
"""

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict, computed_field
from pydantic.alias_generators import to_camel

from app.cricket.model import Delivery, MatchSetup

BALLS_PER_OVER = 6
MAX_WICKETS = 10


def overs_text(legal_balls: int) -> str:
    """27 legal balls -> "4.3": four complete overs and three balls."""
    return f"{legal_balls // BALLS_PER_OVER}.{legal_balls % BALLS_PER_OVER}"


def per_over(runs: int, legal_balls: int) -> float:
    return round(runs * BALLS_PER_OVER / legal_balls, 2) if legal_balls else 0.0


class CamelModel(BaseModel):
    """snake_case in Python, camelCase in the JSON we send."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class BatterLine(CamelModel):
    name: str
    runs: int = 0
    balls: int = 0
    fours: int = 0
    sixes: int = 0
    out: bool = False
    dismissal: str | None = None  # e.g. "c Rohan Bose b Zaid Ansari"

    @computed_field
    @property
    def strike_rate(self) -> float:
        return round(self.runs * 100 / self.balls, 2) if self.balls else 0.0


class BowlerLine(CamelModel):
    name: str
    legal_balls: int = 0
    runs: int = 0
    wickets: int = 0

    @computed_field
    @property
    def overs(self) -> str:
        return overs_text(self.legal_balls)

    @computed_field
    @property
    def economy(self) -> float:
        return per_over(self.runs, self.legal_balls)


class Extras(CamelModel):
    wide: int = 0
    noball: int = 0
    bye: int = 0
    legbye: int = 0

    @computed_field
    @property
    def total(self) -> int:
        return self.wide + self.noball + self.bye + self.legbye


class FallOfWicket(CamelModel):
    wicket: int
    runs: int
    overs: str
    player: str


class Partnership(CamelModel):
    batters: list[str]
    runs: int = 0
    balls: int = 0


class OverSummary(CamelModel):
    over: int  # 0-based, like everywhere else
    runs: int = 0
    wickets: int = 0


class InningsCard(CamelModel):
    innings: int
    batting_team: str
    bowling_team: str
    max_balls: int
    target: int | None = None  # second innings only
    runs: int = 0
    wickets: int = 0
    legal_balls: int = 0
    extras: Extras
    batters: list[BatterLine] = []
    bowlers: list[BowlerLine] = []
    fall_of_wickets: list[FallOfWicket] = []
    partnerships: list[Partnership] = []
    over_summaries: list[OverSummary] = []
    # Who faces the next ball. None = a new batter is walking in.
    striker: str | None = None
    non_striker: str | None = None
    bowler: str | None = None  # bowled the latest ball

    @computed_field
    @property
    def overs(self) -> str:
        return overs_text(self.legal_balls)

    @computed_field
    @property
    def run_rate(self) -> float:
        return per_over(self.runs, self.legal_balls)

    @computed_field
    @property
    def balls_left(self) -> int:
        return self.max_balls - self.legal_balls

    @computed_field
    @property
    def runs_needed(self) -> int | None:
        return None if self.target is None else max(0, self.target - self.runs)

    @computed_field
    @property
    def required_run_rate(self) -> float | None:
        if self.runs_needed is None or self.balls_left == 0:
            return None
        return per_over(self.runs_needed, self.balls_left)

    @computed_field
    @property
    def complete(self) -> bool:
        return self.wickets == MAX_WICKETS or self.balls_left == 0 or self.runs_needed == 0

    def score(self) -> dict[str, object]:
        """The small scoreboard stored with every ball and sent to every fan."""
        return {
            "runs": self.runs,
            "wickets": self.wickets,
            "overs": self.overs,
            "legalBalls": self.legal_balls,
            "runRate": self.run_rate,
            "target": self.target,
            "requiredRunRate": self.required_run_rate,
        }


class Scorecard(CamelModel):
    innings: list[InningsCard]
    result: str | None = None  # set once the match is over

    @property
    def current(self) -> InningsCard:
        return self.innings[-1]


def next_pair(ball: Delivery) -> tuple[str | None, str | None]:
    """Who is (on strike, at the other end) after this ball. None = a new batter comes in.

    Batters swap ends when they run an odd number, and again at the end of an over.
    Simplification: after a run-out the new batter takes the end of the player who is out.
    """
    if ball.extras_type == "wide":
        ran = ball.extras - 1  # the first run is the penalty, nobody ran it
    elif ball.extras_type in ("bye", "legbye"):
        ran = ball.extras
    else:
        ran = ball.bat_runs
    striker: str | None = ball.batter
    non_striker: str | None = ball.non_striker
    if ran % 2 == 1:
        striker, non_striker = non_striker, striker
    if ball.wicket:
        striker = None if striker == ball.wicket["playerOut"] else striker
        non_striker = None if non_striker == ball.wicket["playerOut"] else non_striker
    if ball.is_legal and ball.ball == BALLS_PER_OVER:
        striker, non_striker = non_striker, striker
    return striker, non_striker


def _dismissal(ball: Delivery) -> str:
    kind, fielder = ball.wicket["kind"], ball.wicket.get("fielder")
    if kind == "run out":
        return f"run out ({fielder})"
    prefix = {"caught": f"c {fielder} ", "stumped": f"st {fielder} ", "lbw": "lbw "}.get(kind, "")
    return f"{prefix}b {ball.bowler}"


def _line(lines: list, cls: type, name: str):
    """Find a player's line, or add one: players are listed in order of appearance."""
    for line in lines:
        if line.name == name:
            return line
    lines.append(cls(name=name))
    return lines[-1]


def _add(card: InningsCard, ball: Delivery) -> None:
    """Apply one ball to an innings."""
    batter = _line(card.batters, BatterLine, ball.batter)
    _line(card.batters, BatterLine, ball.non_striker)
    bowler = _line(card.bowlers, BowlerLine, ball.bowler)
    faced = ball.extras_type != "wide"  # a no-ball counts as a ball faced, a wide doesn't

    card.runs += ball.runs
    card.legal_balls += ball.is_legal
    if ball.extras_type:
        setattr(card.extras, ball.extras_type, getattr(card.extras, ball.extras_type) + ball.extras)

    batter.runs += ball.bat_runs
    batter.balls += faced
    batter.fours += ball.bat_runs == 4
    batter.sixes += ball.bat_runs == 6

    # Byes and leg-byes are not the bowler's fault
    bowler.runs += ball.bat_runs if ball.extras_type in ("bye", "legbye") else ball.runs
    bowler.legal_balls += ball.is_legal

    if not card.over_summaries or card.over_summaries[-1].over != ball.over:
        card.over_summaries.append(OverSummary(over=ball.over))
    over = card.over_summaries[-1]
    over.runs += ball.runs

    pair = {ball.batter, ball.non_striker}
    if not card.partnerships or set(card.partnerships[-1].batters) != pair:
        card.partnerships.append(Partnership(batters=[ball.batter, ball.non_striker]))
    card.partnerships[-1].runs += ball.runs
    card.partnerships[-1].balls += faced

    if ball.wicket:
        card.wickets += 1
        over.wickets += 1
        bowler.wickets += ball.wicket["kind"] != "run out"
        out = _line(card.batters, BatterLine, ball.wicket["playerOut"])
        out.out, out.dismissal = True, _dismissal(ball)
        card.fall_of_wickets.append(
            FallOfWicket(wicket=card.wickets, runs=card.runs, overs=card.overs, player=out.name)
        )

    card.striker, card.non_striker = next_pair(ball)
    card.bowler = ball.bowler


def _result(first: InningsCard, second: InningsCard) -> str:
    if second.runs > first.runs:
        left = MAX_WICKETS - second.wickets
        return f"{second.batting_team} won by {left} wicket{'s' if left != 1 else ''}"
    if second.runs == first.runs:
        return "Match tied"
    margin = first.runs - second.runs
    return f"{first.batting_team} won by {margin} run{'s' if margin != 1 else ''}"


def fold(balls: Iterable[Delivery], setup: MatchSetup) -> Scorecard:
    """Build the scorecard from every ball of one match, in order."""

    def new_innings(number: int, target: int | None = None) -> InningsCard:
        return InningsCard(
            innings=number,
            batting_team=setup.batting(number).name,
            bowling_team=setup.bowling(number).name,
            max_balls=setup.overs * BALLS_PER_OVER,
            target=target,
            extras=Extras(),
        )

    card = Scorecard(innings=[new_innings(1)])
    for ball in balls:
        _add(card.current, ball)
        if card.current.complete:
            if card.current.innings == 1:
                card.innings.append(new_innings(2, target=card.current.runs + 1))
            else:
                card.result = _result(*card.innings)
    return card
