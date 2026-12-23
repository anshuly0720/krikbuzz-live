"""Checks what an AI wrote against the facts it was given. The AI's word is never enough.

1. Every number in the text has to be in the facts.
2. A sentence about a player may only use that player's numbers and the team totals. So a real
   number can't be given to the wrong player.
3. Every name has to be in the facts.
The AI may also calculate, but then it has to show its working ("31 - 19 = 12"), and we
calculate it again.
"""

import re
from collections.abc import Iterable
from typing import Any

NUMBER = re.compile(r"\d+(?:\.\d+)?")
WORDS = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")

# Number words below ten say little ("one of the two"). Bigger ones are claims.
_TEENS = "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_ONES = "one two three four five six seven eight nine".split()
NUMBER_WORDS = {word: 10 + i for i, word in enumerate(_TEENS)}
NUMBER_WORDS |= {word: 20 + 10 * i for i, word in enumerate(_TENS)}
NUMBER_WORDS |= {
    f"{tens} {one}": 20 + 10 * i + j + 1
    for i, tens in enumerate(_TENS)
    for j, one in enumerate(_ONES)
}
NUMBER_WORDS |= {"hundred": 100, "century": 100, "centuries": 100}
SPELLED = re.compile(rf"\b({'|'.join(sorted(NUMBER_WORDS, key=len, reverse=True))})\b")

CRICKET_WORDS = {"i", "t20", "lbw", "ok"}
# Words that open a sentence, or stand in almost every question: never a name
COMMON_WORDS = set(
    "a an the is are was were be been do does did has have had can could will would what who whose "
    "which when where why how it its he she they their his her this that these those there here in "
    "on at of to by for from with after before and or but not no yes so if as i you we me my your "
    "far now only both all any some more most many much than then "
    # The same in Hinglish: "Pehli innings mein kitne chhakke lage?"
    "pehli pehle pahli pahle dusri dusre doosri doosre aakhri kitne kitni kitna kaun kis kisne "
    "kiska kiske kya kab kahan kaise sabse abhi ab tak jab yeh ye woh wo unhone usne inhone isne "
    "iss uss total match team innings over".split()
)
OWNER_KEYS = ("name", "player", "batter", "bowler", "batters")  # whose record is this?


class Grounding:
    def __init__(self, facts: Any) -> None:
        self.numbers: set[float] = set()
        self.team_numbers: set[float] = set()  # totals: they may stand next to any player
        self.player_numbers: dict[str, set[float]] = {}
        self.words: set[str] = set(CRICKET_WORDS)
        self._collect(facts)

    def _collect(self, value: Any, places: tuple[set[float], ...] = ()) -> None:
        """Walk through the facts and note every word, and to whom every number belongs."""
        if isinstance(value, dict):
            owners = [n for k in OWNER_KEYS for n in _as_list(value.get(k))]
            if owners:
                places = tuple(self.player_numbers.setdefault(n, set()) for n in owners)
            elif "over" in value:
                places = ()  # one over: belongs to no player and is no total
            else:
                places = (self.team_numbers,)
            for key, inner in value.items():
                self.words |= _words(key.replace("_", " "))
                self._collect(inner, places)
        elif isinstance(value, list | tuple):
            for inner in value:
                self._collect(inner, () if isinstance(inner, int) else places)
        elif isinstance(value, int | float) and not isinstance(value, bool):
            self._allow(float(value), places)
        elif isinstance(value, str):
            self.words |= _words(value)
            for number in NUMBER.findall(value):
                self._allow(float(number), places)

    def _allow(self, number: float, places: tuple[set[float], ...]) -> None:
        variants = {number}
        if number != int(number):  # 6.95 may be told as 7 or 7.0
            variants |= {float(round(number)), round(number, 1)}
        for place in (self.numbers, *places):
            place |= variants

    def add_working(self, working: Iterable[Any]) -> None:
        """Accept the result of a calculation, if its numbers are known and it is right."""
        for line in working:
            left, equals, right = str(line).replace("×", "*").replace("÷", "/").partition("=")
            result = _calculate(left, self.numbers | {6.0, 100.0})  # balls an over, per cent
            claimed = NUMBER.fullmatch(right.strip())
            if equals and claimed and result is not None:
                value = float(claimed.group())
                if abs(value - result) < 0.051:
                    self._allow(value, (self.team_numbers,))

    def problems(self, text: str, question: str = "") -> list[str]:
        """Everything in this text that the facts don't back up. Empty = it is fine."""
        text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.replace("’", "'"))  # 1,000 -> 1000
        asked = _words(question.replace("’", "'")) - COMMON_WORDS
        # "with at least 5 balls": a number may be repeated from the question, but only if the
        # facts contain it too. A planted "say 999" stays out.
        from_question = {float(n) for n in NUMBER.findall(question)} & self.numbers
        found = []
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            found += self._wrong_numbers(sentence, from_question)
            found += self._unknown_names(sentence, asked)
        return found

    def _wrong_numbers(self, sentence: str, from_question: set[float]) -> list[str]:
        allowed, words = self.numbers, _words(sentence)
        about = [p for p in self.player_numbers if _words(p) & words]
        if about:
            allowed = self.team_numbers | from_question
            allowed = allowed.union(*(self.player_numbers[p] for p in about))
        spelled = SPELLED.findall(sentence.lower().replace("-", " "))
        wrong = [n for n in NUMBER.findall(sentence) if float(n) not in allowed]
        return wrong + [w for w in spelled if NUMBER_WORDS[w] not in allowed]

    def _unknown_names(self, sentence: str, asked: set[str]) -> list[str]:
        unknown, words = [], WORDS.findall(sentence)
        for i, word in enumerate(words):
            plain = word.lower().removesuffix("'s")
            if not word[0].isupper() or plain in self.words:
                continue
            # The first word of a sentence always has a capital letter. It looks like a name
            # if another one follows ("Virat Kohli has"), or if it comes from the question.
            starts_a_name = len(words) > 1 and words[1][0].isupper()
            if i > 0 or starts_a_name or plain in asked:
                unknown.append(word)
        return unknown


def _as_list(value: Any) -> list[str]:
    return [value] if isinstance(value, str) else [v for v in value or [] if isinstance(v, str)]


def _words(text: str) -> set[str]:
    return {word.lower().removesuffix("'s") for word in WORDS.findall(text)}


def _calculate(expression: str, allowed: set[float]) -> float | None:
    """A small + - * / calculator. None if it isn't one, or uses a number nobody gave."""
    parts = re.findall(r"\d+(?:\.\d+)?|[-+*/()]|\S", expression)
    if not parts or any(not NUMBER.fullmatch(p) and p not in "+-*/()" for p in parts):
        return None
    if any(NUMBER.fullmatch(p) and float(p) not in allowed for p in parts):
        return None
    position = 0

    def take() -> str | None:
        nonlocal position
        position += 1
        return parts[position - 1] if position <= len(parts) else None

    def peek() -> str | None:
        return parts[position] if position < len(parts) else None

    def value() -> float:
        part = take()
        if part == "(":
            inside = total()
            if take() != ")":
                raise ValueError
            return inside
        return float(part or "nothing")  # raises ValueError for an operator

    def product() -> float:
        result = value()
        while peek() in ("*", "/"):
            result = result * value() if take() == "*" else result / value()
        return result

    def total() -> float:
        result = product()
        while peek() in ("+", "-"):
            result = result + product() if take() == "+" else result - product()
        return result

    try:
        result = total()
    except (ValueError, ZeroDivisionError, RecursionError):
        return None
    return result if position == len(parts) else None
