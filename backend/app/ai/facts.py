"""Everything the AI may know about a match, as plain data made from the scorecard.

Totals, rates and "who has the most" are already worked out here. A model that only has to
read a number can't get it wrong, one that has to calculate it can.
Overs are numbered the way fans say them: the first over is 1 (inside our code it is 0).
"""

import json
from collections.abc import Sequence
from typing import Any

from app.cricket.fold import BatterLine, InningsCard, OverSummary, Partnership, Scorecard
from app.cricket.model import Delivery, MatchSetup

LAST_BALLS = 8


def innings_facts(card: InningsCard) -> dict[str, Any]:
    total, overs = [0, 0], []
    for over in card.over_summaries:
        total = [total[0] + over.runs, total[1] + over.wickets]
        overs.append({"over": over.over + 1, "runs": over.runs, "score_after": _score(*total)})
    facts = {
        "batting_team": card.batting_team,
        "bowling_team": card.bowling_team,
        "score": _score(card.runs, card.wickets),
        "wickets_left": 10 - card.wickets,
        "overs": card.overs,
        "run_rate": card.run_rate,
        "finished": card.complete,
        "total_fours": sum(line.fours for line in card.batters),
        "total_sixes": sum(line.sixes for line in card.batters),
        "batters": [_batter(line) for line in card.batters],
        "bowlers": [
            {
                "name": line.name,
                "overs": line.overs,
                "runs": line.runs,
                "wickets": line.wickets,
                "economy": line.economy,
            }
            for line in card.bowlers
        ],
        "extras": card.extras.model_dump(),
        "fall_of_wickets": [
            {"player": w.player, "score": _score(w.runs, w.wicket), "at": w.overs}
            for w in card.fall_of_wickets
        ],
        "partnerships": [_partnership(p) for p in card.partnerships],
        "runs_per_over": overs,
        "leaders": _leaders(card),
    }
    if card.target is not None:
        facts["target"] = card.target
        if not card.complete:
            facts["runs_needed"] = card.runs_needed
            facts["required_run_rate"] = card.required_run_rate
    if not card.complete:
        facts["balls_left"] = card.balls_left
    return facts


def match_facts(
    scorecard: Scorecard, balls: Sequence[Delivery], setup: MatchSetup
) -> dict[str, Any]:
    card = scorecard.current
    facts: dict[str, Any] = {
        "match": f"{scorecard.innings[0].batting_team} against {scorecard.innings[0].bowling_team}",
        "overs_per_innings": card.max_balls // 6,
        "batted_first": scorecard.innings[0].batting_team,
        "result": scorecard.result or "none yet, the match is still being played",
        "have_not_batted": _have_not_batted(scorecard, setup),
        "innings": [innings_facts(innings) for innings in scorecard.innings],
        "last_balls": [
            {"at": f"{b.over}.{b.ball}", "bowler": b.bowler, "batter": b.batter, "what": what(b)}
            for b in balls[-LAST_BALLS:]
        ],
    }
    if not scorecard.result:
        facts["now"] = {
            "innings": card.innings,
            "on_strike": card.striker or "a new batter is walking in",
            "other_end": card.non_striker or "a new batter is walking in",
            "bowler_of_latest_ball": card.bowler,
        }
    return facts


def _have_not_batted(scorecard: Scorecard, setup: MatchSetup) -> dict[str, list[str]]:
    seen = {line.name for card in scorecard.innings for line in card.batters}
    teams = (setup.batting_first, setup.batting_second)
    return {team.name: [p for p in team.players if p not in seen] for team in teams}


def as_text(value: Any) -> str:
    """The facts as short JSON. A list of similar records becomes a table, so the column names
    are sent once and not for every line. That saves a third of the text, and the free plans
    count every word: shorter facts mean more questions per minute.
    """

    def short(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: short(inner) for key, inner in value.items()}
        if isinstance(value, list) and len(value) > 1 and all(isinstance(v, dict) for v in value):
            columns = list(value[0])
            if all(list(v) == columns for v in value) and "batting_team" not in columns:
                return {"columns": columns, "rows": [list(v.values()) for v in value]}
        return [short(inner) for inner in value] if isinstance(value, list) else value

    return json.dumps(short(value), separators=(",", ":"), ensure_ascii=False)


def what(ball: Delivery) -> str:
    """One ball in a few words, for example "four, driven through extra cover"."""
    if ball.wicket:
        fielder = f" by {ball.wicket['fielder']}" if ball.wicket.get("fielder") else ""
        text = f"WICKET, {ball.wicket['playerOut']} {ball.wicket['kind']}{fielder}"
        return f"{text}, {ball.bat_runs} run completed" if ball.bat_runs else text
    kind = {"wide": "wide", "noball": "no-ball", "bye": "byes", "legbye": "leg byes"}
    names = {0: "no run", 1: "one run", 2: "two runs", 3: "three runs", 4: "four", 6: "six"}
    if ball.extras_type == "noball" and ball.bat_runs:
        text = f"no-ball, and {names[ball.bat_runs]} off the bat"
    elif ball.extras_type:
        text = f"{kind[ball.extras_type]}, {ball.extras} to the total"
    else:
        text = names[ball.bat_runs]
    return f"{text}, {ball.shot}" if ball.shot else text


def _score(runs: int, wickets: int) -> str:
    return f"{runs}/{wickets}"


def _batter(line: BatterLine) -> dict[str, Any]:
    return {
        "name": line.name,
        "runs": line.runs,
        "balls": line.balls,
        "fours": line.fours,
        "sixes": line.sixes,
        "strike_rate": line.strike_rate,
        "out": line.dismissal or "not out",
    }


def _partnership(p: Partnership) -> dict[str, Any]:
    return {"batters": p.batters, "runs": p.runs, "balls": p.balls}


def _leaders(card: InningsCard) -> dict[str, Any]:
    """The "who has the most" questions, with ties. Empty categories are left out."""
    faced = [b for b in card.batters if b.balls >= 5]
    bowled = [b for b in card.bowlers if b.legal_balls >= 6]
    done = [o for o in card.over_summaries if card.complete or o.over < card.legal_balls // 6]

    def best(lines: list[Any], value, lowest: bool = False) -> list[Any]:
        if not lines:
            return []
        top = (min if lowest else max)(value(line) for line in lines)
        return [line for line in lines if value(line) == top] if top or lowest else []

    def names(lines: list[Any]) -> list[str]:
        return [line.name for line in lines]

    def numbers(overs: list[OverSummary]) -> list[int]:
        return [o.over + 1 for o in overs]

    leaders = {
        "most_runs": names(best(card.batters, lambda b: b.runs)),
        "most_sixes": names(best(card.batters, lambda b: b.sixes)),
        "most_fours": names(best(card.batters, lambda b: b.fours)),
        "highest_strike_rate_of_batters_with_5_balls": names(best(faced, lambda b: b.strike_rate)),
        "most_wickets": names(best(card.bowlers, lambda b: b.wickets)),
        "best_economy_of_bowlers_with_1_over": names(best(bowled, lambda b: b.economy, True)),
        "worst_economy_of_bowlers_with_1_over": names(best(bowled, lambda b: b.economy)),
        "overs_with_most_runs": numbers(best(done, lambda o: o.runs)),
        "overs_with_fewest_runs": numbers(best(done, lambda o: o.runs, True)),
        "biggest_partnership": [p.batters for p in best(card.partnerships, lambda p: p.runs)],
    }
    return {key: value for key, value in leaders.items() if value}
