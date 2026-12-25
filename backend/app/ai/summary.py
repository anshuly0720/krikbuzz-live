"""A headline and three highlights for a finished innings.

There is always a summary built by code, ready in the same moment. If somebody is watching,
the AI writes a nicer one, which replaces it after the same check that Ask uses.

That check knows names and numbers, but not who beat whom. So who won is never left to the AI:
after the match the headline stays ours, and the AI may not write about winning at all.
"""

import re
from typing import Any

from app.ai.facts import innings_facts
from app.ai.grounding import Grounding
from app.cricket.fold import InningsCard, Partnership

RULES = """You write the summary of one finished innings of a cricket match for fans.
- Use only FACTS. Every number and name has to be in FACTS. No records, history or predictions.
- Don't write who won or lost. The page says that already.
- "headline": at most 10 words, with the team and the score. If FACTS has a headline, copy it.
- "highlights": exactly three sentences of at most 20 words, each about something different:
  the best batter, the best bowler, and a partnership or an over that mattered.
- "leaders" already says who has the most. Overs are numbered like fans say them.
Answer with JSON: {"headline": "...", "highlights": ["...", "...", "..."]}"""

WHO_WON = re.compile(
    r"\b(won|wins?|winn(ing|ers?)|beat|beats|victor(y|ies|ious)|defeat(s|ed)?|triumph(s|ed)?"
    r"|los(e|es|t|ing) (by|to|the (match|game)))\b",
    re.I,
)

Summary = tuple[str, list[str]]  # headline, highlights


def summary_facts(card: InningsCard, result: str | None) -> dict[str, Any]:
    facts = innings_facts(card)
    return facts | {"headline": prepared_summary(card, result)[0]} if result else facts


def check_summary(reply: dict[str, Any], facts: dict[str, Any]) -> Summary | None:
    ours = facts.get("headline")  # only after the match
    headline, highlights = ours or reply.get("headline"), reply.get("highlights")
    if not isinstance(highlights, list) or len(highlights) != 3:
        return None
    grounding = Grounding(facts)
    for text in highlights if ours else [headline, *highlights]:
        if not isinstance(text, str) or not 5 <= len(text) <= 200:
            return None
        if WHO_WON.search(text) or grounding.problems(text):
            return None
    return " ".join(headline.split()), [" ".join(text.split()) for text in highlights]


def prepared_summary(card: InningsCard, result: str | None) -> Summary:
    team = card.batting_team
    score = f"{card.runs}/{card.wickets}"
    if result and result.startswith(team):
        headline = f"{result}, finishing on {score}"
    elif result:
        headline = f"{result}, {team} stopped at {score}"
    else:
        headline = f"{team} finish on {score}"
    batter = max(card.batters, key=lambda b: (b.runs, -b.balls))
    bowler = max(card.bowlers, key=lambda b: (b.wickets, -b.runs))
    pair: Partnership = max(card.partnerships, key=lambda p: p.runs)
    best_over = max(card.over_summaries, key=lambda o: o.runs)
    highlights = [
        f"{batter.name} led the batting with {batter.runs} from {batter.balls} balls.",
        f"{bowler.name} took {bowler.wickets} for {bowler.runs} in {bowler.overs} overs.",
        f"{pair.batters[0]} and {pair.batters[1]} put on {pair.runs} from {pair.balls} balls."
        if pair.runs > best_over.runs
        else f"Over {best_over.over + 1} was the most expensive, with {best_over.runs} runs.",
    ]
    return headline, highlights
