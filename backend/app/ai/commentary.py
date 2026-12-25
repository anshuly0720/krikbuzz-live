"""One lively line for every ball, from the AI or from a prepared collection.

The AI is told only what happened on this ball. It gets no score and no history, so it can't
get them wrong, and a line that still mentions some ("another six", "his fifty") is thrown
away by check_line(). Then the ball gets a prepared line. Those were written by an AI too,
once, while we built this (see lines.json). The names and the shot are filled in from the ball.
"""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.cricket.model import Delivery, load_teams

RULES = """You are a lively cricket commentator. Write ONE line of 6 to 20 words for each ball.
- Use only what is given for that ball. Don't mention the score, the over, records, earlier or
  later balls, milestones, the crowd's numbers or the match situation. You don't know them.
- No digits. Write "four" or "six" only if that is what happened.
- Use only the names given for that ball, spelled the same way.
- For a wicket, name the player in "out" and say how it happened.
- Sound like live television: short, vivid, with feeling. Start every line differently, not
  always with the batter's name. No emojis, no hashtags.
Answer with JSON: {"lines": [{"seq": 1, "text": "..."}]}"""

LONGEST_LINE = 170

# What each word claims, and when that is true. All other claims come from _NEVER.
_RUN_WORDS = {
    "single": 1, "two": 2, "double": 2, "couple": 2, "brace": 2, "three": 3, "four": 4,
    "fours": 4, "five": 5, "six": 6, "sixer": 6, "maximum": 6,
}  # fmt: skip
_WICKET_WORDS = {"caught", "catch", "stumped", "stumping", "lbw", "dismissed", "departs", "wicket"}
_NEVER = set(
    # History and statistics: the AI can't know them
    "another again consecutive successive back-to-back second third fifth hundred fifty century "
    "half-century ton hat-trick milestone maiden duck record career season tournament partnership "
    "target chase lead score scoreboard total overs average today earlier previous last final "
    "unbeaten captain debut "
    # Things that didn't happen
    "review drs dropped drops drop dropping injured injury helmet replay rain free-hit".split()
)


def facts_for_ai(ball: Delivery, seq: int) -> dict[str, Any]:
    kinds = {"wide": "a wide", "noball": "a no-ball"}
    runs = {0: "no run", 1: "a single", 2: "two runs", 3: "three runs", 4: "four", 6: "six"}
    byes = {1: "one {}", 2: "two {}s", 3: "three {}s", 4: "four {}s, all the way to the rope"}
    facts: dict[str, Any] = {"seq": seq, "bowler": ball.bowler, "batter": ball.batter}
    if ball.wicket:
        facts |= {"what": f"WICKET, {ball.wicket['kind']}", "out": ball.wicket["playerOut"]}
        if ball.wicket.get("fielder"):
            facts["fielder"] = ball.wicket["fielder"]
    elif ball.extras_type in ("bye", "legbye"):
        name = "bye" if ball.extras_type == "bye" else "leg bye"
        facts["what"] = byes[ball.extras].format(name)
    elif ball.extras_type:
        facts["what"] = kinds[ball.extras_type]
        if ball.bat_runs:
            facts["what"] += f", and {runs[ball.bat_runs]} off the bat"
    else:
        facts["what"] = runs[ball.bat_runs]
    if ball.shot:
        facts["how"] = ball.shot
    return facts


def is_moment(ball: Delivery) -> bool:
    """A wicket or a boundary: what fans want to read about first."""
    return bool(ball.wicket) or ball.bat_runs in (4, 6)


def lines_in(reply: dict[str, Any]) -> dict[int, Any]:
    """The AI's lines by the number of their ball. What doesn't look like a line is left out."""
    lines = reply.get("lines")
    return {
        line["seq"]: line.get("text")
        for line in (lines if isinstance(lines, list) else [])
        if isinstance(line, dict) and isinstance(line.get("seq"), int)
    }


def tidy(text: str) -> str:
    text = " ".join(text.split())
    return text if text[-1] in ".!?…" else text + "."


def check_line(text: Any, ball: Delivery) -> bool:
    """Does this line say only what happened on this ball?"""
    if not isinstance(text, str) or not 10 <= len(text) <= LONGEST_LINE or re.search(r"\d", text):
        return False
    words = re.findall(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", text)
    lower = {re.sub(r"['’]s$", "", w.lower()) for w in words}
    given = set(re.findall(r"\w+", ball.shot or ""))  # "deep third" is a place on the field
    if (lower - given) & _NEVER:
        return False

    runs = ball.runs if ball.extras_type in ("bye", "legbye", "wide") else ball.bat_runs
    if any(word in lower and _RUN_WORDS[word] != runs for word in _RUN_WORDS):
        return False
    if lower & {"boundary", "rope", "ropes", "fence"} and runs not in (4, 5, 6):
        return False
    if re.search(r"\b(a|one) (leg[- ]?)?bye\b" if runs != 1 else r"byes\b", text, re.IGNORECASE):
        return False  # "they sneak a bye", but it was four

    kind = ball.wicket["kind"] if ball.wicket else None
    if kind is None and lower & _WICKET_WORDS:
        return False
    if kind and not _parts(ball.wicket["playerOut"]) & lower:
        return False  # a wicket without the name of the player who is out
    others = {"caught": {"caught", "catch"}, "stumped": {"stumped", "stumping"}, "lbw": {"lbw"}}
    if kind and any(lower & claims for how, claims in others.items() if how != kind):
        return False

    # Names: the players of this ball and nobody else
    here = {ball.batter, ball.bowler, *(v for v in (ball.wicket or {}).values() if v)}
    allowed = set().union(*map(_parts, here))
    if lower & (_all_names() - allowed):
        return False
    for before, word in zip(["."] + re.findall(r"\S+", text), words, strict=False):
        plain = re.sub(r"['’]s$", "", word.lower())
        starts_sentence = before[-1] in '.!?:"“'
        if word[0].isupper() and not starts_sentence and not word.isupper():
            if plain not in allowed:
                return False
    return True


def _parts(name: str) -> set[str]:
    return set(name.lower().split())


@lru_cache
def _all_names() -> set[str]:
    return set().union(*(_parts(p) for team in load_teams() for p in team.players))


# ---- prepared lines --------------------------------------------------------------


@lru_cache
def _prepared() -> dict[str, list[str]]:
    return json.loads(Path(__file__).with_name("lines.json").read_text(encoding="utf-8"))


def _kind(ball: Delivery) -> str:
    if ball.wicket:
        return ball.wicket["kind"]
    if ball.extras_type == "noball" and ball.bat_runs:
        return "noball_runs"
    if ball.extras_type in ("bye", "legbye"):
        return f"{ball.extras_type}_{ball.extras}"
    return ball.extras_type or str(ball.bat_runs)


def prepared_line(ball: Delivery, seq: int) -> str:
    """Always the same line for the same ball. Two balls in a row never get the same one."""
    lines = _prepared()[_kind(ball)]
    wicket = ball.wicket or {}
    line = lines[seq % len(lines)].format(
        batter=_last_name(ball.batter),
        bowler=_last_name(ball.bowler),
        out=wicket.get("playerOut") or "",
        fielder=_last_name(wicket.get("fielder") or ""),
        shot=ball.shot or "",
    )
    return re.sub(r"(?:^|(?<=[.!?] ))[a-z]", lambda letter: letter.group().upper(), line)


def _last_name(name: str) -> str:
    return name.rpartition(" ")[2]
