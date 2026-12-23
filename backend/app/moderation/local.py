"""The first check on every chat message: a word list, here in the process.

Why before any AI: it takes microseconds, costs nothing and works when the AI service is
down. The usual tricks (l3tters, s.p.a.c.i.n.g, repeeeated letters, f**k) are undone first.
Whole words are compared, so "class" or "Scunthorpe" can't be blocked by accident.
"""

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

LEET = str.maketrans({"@": "a", "4": "a", "3": "e", "1": "i", "0": "o", "$": "s", "5": "s"})
HINDI = "\u0900-\u097f"
LETTER = f"a-z{HINDI}"


def normalize(text: str) -> str:
    """Lower case letters and single spaces. A * inside a word stays, it hides a letter."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")  # invisible characters
    text = re.sub(r"[\u0300-\u036f]", "", text)  # accents
    text = re.sub(rf"(?<=[{LETTER}])[!|](?=[{LETTER}])", "i", text)
    text = re.sub(r"\S*[a-z]\S*", lambda word: word.group().translate(LEET), text)
    text = re.sub(rf"[^{LETTER}*]+", " ", text)
    text = re.sub(rf"(?<![{LETTER}*])\*+|\*+(?![{LETTER}*])", " ", text)  # not inside a word
    text = re.sub(r"\*{3,}", "**", text)
    text = re.sub(rf"([{LETTER}])\1{{2,}}", r"\1\1", text)  # fuuuuck -> fuuck
    return " ".join(text.split())


def _join_spelled_out(text: str) -> str:
    """'f u c k you' -> 'fuck you'"""
    return re.sub(r"\b(?:[a-z] ){2,}[a-z]\b", lambda m: m.group().replace(" ", ""), text)


def _word(word: str) -> str:
    """A regular expression for one word: letters may repeat, and * may hide the inner ones."""
    prefix = word.endswith("*")
    letters = word.removesuffix("*")
    parts = [f"{letters[0]}+", *(rf"(?:{c}+|\*)" for c in letters[1:-1]), f"{letters[-1]}+"]
    return "".join(parts) + (f"[{LETTER}]*" if prefix else "")


def _phrase(phrase: str) -> str:
    anything = rf"(?: [{LETTER}*]+){{0,3}} "
    return anything.join(" ".join(map(_word, part.split())) for part in phrase.split("~"))


@lru_cache
def _patterns() -> list[tuple[str, re.Pattern[str]]]:
    groups: dict[str, list[str]] = {}
    lines = Path(__file__).with_name("blocklist.txt").read_text(encoding="utf-8").splitlines()
    for line in map(str.strip, lines):
        if line.startswith("["):
            entries = groups.setdefault(line.strip("[]"), [])
        elif line and not line.startswith("#"):
            entries.append(_phrase(unicodedata.normalize("NFKD", line)))
    start, end = rf"(?<![{LETTER}*])", rf"(?![{LETTER}*])"
    return [(g, re.compile(f"{start}(?:{'|'.join(e)}){end}")) for g, e in groups.items()]


def find_abuse(text: str) -> str | None:
    """The reason to block this text ("abuse", "hate" or "threat"), or None if it is fine."""
    plain = normalize(text)
    for version in (plain, _join_spelled_out(plain)):
        for reason, pattern in _patterns():
            if pattern.search(version):
                return reason
    return None
