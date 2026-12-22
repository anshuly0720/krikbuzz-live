"""The basic cricket data types: a team, a match setup and one delivery.

Why: plain data with no database or network, so the rules can be tested alone.
Delivery has the same field names as the balls table, so the scorecard code
accepts either one.
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Team:
    name: str
    short: str
    players: list[str]  # in batting order
    keeper: str
    bowlers: list[str]


@dataclass(frozen=True)
class MatchSetup:
    batting_first: Team
    batting_second: Team
    overs: int  # per innings

    def batting(self, innings: int) -> Team:
        return self.batting_first if innings == 1 else self.batting_second

    def bowling(self, innings: int) -> Team:
        return self.batting_second if innings == 1 else self.batting_first


@dataclass(frozen=True)
class Delivery:
    innings: int
    over: int  # 0-based
    ball: int  # legal balls bowled in this over, after this delivery
    batter: str
    non_striker: str
    bowler: str
    runs: int  # total: bat_runs + extras
    bat_runs: int
    extras: int
    extras_type: str | None  # wide | noball | bye | legbye
    is_legal: bool
    wicket: dict[str, str | None] | None  # {"kind", "playerOut", "fielder"}
    shot: str | None


@lru_cache
def load_teams() -> tuple[Team, Team]:
    data = json.loads(Path(__file__).with_name("rosters.json").read_text(encoding="utf-8"))
    first, second = (Team(**team) for team in data["teams"])
    return first, second


def make_setup(batting_first: str, overs: int) -> MatchSetup:
    """batting_first is a team name (the toss result, stored on the match row)."""
    first, second = load_teams()
    if batting_first == second.name:
        first, second = second, first
    return MatchSetup(first, second, overs)
