"""Answers the most common questions straight from the scorecard, without any AI.

Why: an answer built by code from the scorecard can't be invented, takes a millisecond, costs
nothing and works when every AI is down.

A rule may only answer if it knows EVERY word of the question. "What is the score?" is ours.
"What was the score yesterday?" contains a word the rule doesn't know, so it goes to the AI,
which has to find the answer in the facts or refuse. Better no quick answer than a wrong one.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.cricket.fold import BatterLine, BowlerLine, InningsCard, Scorecard
from app.cricket.model import MatchSetup

ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
# Words that don't change what is being asked
FILLER = set(
    "a an the is are was were be been it its he she they them their of in on at to for by from "
    "and with this that these those there i we us me my you your please tell show give can could "
    "do does did has have had so far now right currently current moment today live match game "
    "what whats who whos whose which how many much get got just player team side any "
    "until till yet up".split()
)
SAME = {
    "batsman": "batter", "batsmen": "batter", "batters": "batter", "bowlers": "bowler",
    "wicket": "wickets", "wkts": "wickets", "sixers": "sixes", "six": "sixes", "four": "fours",
    "boundary": "boundaries", "run": "runs", "ball": "balls", "delivery": "balls",
    "deliveries": "balls", "scores": "score", "scoring": "score", "wide": "wides",
    "partnerships": "partnership", "stand": "partnership", "highest": "most", "top": "most",
    "leading": "most", "best": "most", "maximum": "most", "biggest": "most", "largest": "most",
    "scorers": "scorer", "latest": "last", "recent": "last", "remaining": "left",
    "remain": "left", "needed": "need", "needs": "need", "required": "need", "require": "need",
    "asking": "need", "rrr": "need rate", "crr": "rate", "rr": "rate", "economical": "economy",
    "hits": "hit", "conceded": "given", "gave": "given", "leaked": "given", "taker": "taken",
    "took": "taken", "takes": "taken", "take": "taken", "dismissed": "out", "dismissal": "out",
    "made": "scored", "make": "scored", "won": "win", "winner": "win", "winning": "win",
    "chase": "target", "chasing": "target", "bat": "batting", "batted": "batting",
}  # fmt: skip


@dataclass
class Question:
    words: set[str]
    innings: int | None = None  # "first innings", or the innings of the team they name
    team_without_innings: str | None = None  # they name a team that hasn't batted yet
    players: list[str] = field(default_factory=list)
    number: int | None = None


def understand(text: str, setup: MatchSetup, innings_played: int) -> Question:
    text = re.sub(r"['’]s\b", "", text.lower()).replace("-", " ")
    question = Question(set())
    for number, word in enumerate(ORDINALS, start=1):
        text = re.sub(rf"\b{word}\b", str(number) + "th", text)
    if found := re.search(r"\b([12])(?:st|nd|th)? innings?\b", text):
        question.innings = int(found.group(1))
        text = text.replace(found.group(), " ")

    for number in (1, 2):
        team = setup.batting(number)
        short = team.short.lower()
        parts = [team.name.lower(), *team.name.lower().split(), short, short + "s"]
        pattern = r"\b(?:" + "|".join(sorted(parts, key=len, reverse=True)) + r")\b"
        if re.search(pattern, text):
            text = re.sub(pattern, " ", text)
            if number > innings_played:
                question.team_without_innings = team.name
            question.innings = number
        for player in team.players:
            first, last = player.lower().split()
            pattern = rf"\b(?:{first} {last}|{last}|{first})\b"
            if re.search(pattern, text):
                text = re.sub(pattern, " ", text)
                question.players.append(player)

    if found := re.search(r"\b(\d+)(?:st|nd|rd|th)?\b", text):
        question.number = int(found.group(1))
        text = text.replace(found.group(), " ", 1)
    words = re.findall(r"\w+", text)
    question.words = {w for word in words for w in SAME.get(word, word).split()} - FILLER
    return question


def answer_directly(text: str, scorecard: Scorecard, setup: MatchSetup) -> str | None:
    """The answer, or None if no rule is sure about this question."""
    question = understand(text, setup, len(scorecard.innings))
    if question.team_without_innings and len(question.words) <= 2 and not question.players:
        return f"{question.team_without_innings} haven't batted yet."
    if (question.innings or 0) > len(scorecard.innings) or len(question.players) > 1:
        return None
    for rule in RULES:
        needs_player = rule.player is not None
        if (
            all(question.words & group for group in rule.needs)
            and not question.words - set().union(*rule.needs, rule.also)
            and needs_player == bool(question.players)
            and rule.number == (question.number is not None)
        ):
            if rule.player:
                return rule.player(scorecard, question.players[0])
            return rule.answer(scorecard, question)
    return None


# ---- the answers -----------------------------------------------------------------


def _count(number: int, one: str, many: str | None = None) -> str:
    return f"{number} {one if number == 1 else many or one + 's'}"


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _chosen(scorecard: Scorecard, q: Question) -> InningsCard:
    return scorecard.innings[q.innings - 1] if q.innings else scorecard.current


def _all_or_chosen(scorecard: Scorecard, q: Question) -> list[InningsCard]:
    return [_chosen(scorecard, q)] if q.innings else scorecard.innings


def _score(card: InningsCard) -> str:
    verb = "made" if card.complete else "are"
    text = f"{card.batting_team} {verb} {card.runs}/{card.wickets} after {card.overs} overs"
    return f"{text}, chasing {card.target}" if card.target and not card.complete else text


def score(scorecard: Scorecard, q: Question) -> str:
    text = _score(_chosen(scorecard, q)) + "."
    if q.innings is None and scorecard.result:
        return f"{' '.join(_score(card) + '.' for card in scorecard.innings)} {scorecard.result}."
    return text


def top_scorer(scorecard: Scorecard, q: Question) -> str:
    lines = [(b, c) for c in _all_or_chosen(scorecard, q) for b in c.batters]
    most = max((b.runs for b, _ in lines), default=0)
    if most == 0:
        return "Nobody has scored a run off the bat yet."
    best = [(b, c) for b, c in lines if b.runs == most]
    if len(best) == 1:
        b, c = best[0]
        balls = _count(b.balls, "ball")
        return f"{b.name} of {c.batting_team} is the top scorer, with {b.runs} from {balls}."
    return f"{_and([b.name for b, _ in best])} are the top scorers, with {most} runs each."


def most_wickets(scorecard: Scorecard, q: Question) -> str:
    # "Best bowler of the Mavericks" means the innings in which the Mavericks bowl
    lines = [(b, c) for c in scorecard.innings for b in c.bowlers if b.wickets]
    if q.innings:
        lines = [(b, c) for b, c in lines if c.innings != q.innings]
    if not lines:
        return "No bowler has taken a wicket yet."
    most = max(b.wickets for b, _ in lines)
    best = [(b, c) for b, c in lines if b.wickets == most]
    if len(best) == 1:
        b, c = best[0]
        figures = f"{_count(b.wickets, 'wicket')} for {_count(b.runs, 'run')} in {b.overs} overs"
        return f"{b.name} of {c.bowling_team} has the most wickets: {figures}."
    return f"{_and([b.name for b, _ in best])} have the most, with {_count(most, 'wicket')} each."


def _boundaries(kind: str) -> tuple[Callable, Callable]:
    def value(line: BatterLine) -> int:
        return line.fours + line.sixes if kind == "boundaries" else getattr(line, kind)

    singular = {"fours": "four", "sixes": "six", "boundaries": "boundary"}[kind]

    def how_many(scorecard: Scorecard, q: Question) -> str:
        parts = [
            f"{c.batting_team} have hit {_count(sum(map(value, c.batters)), singular, kind)}"
            for c in _all_or_chosen(scorecard, q)
        ]
        return f"{' and '.join(parts)}."

    def who_most(scorecard: Scorecard, q: Question) -> str:
        lines = [b for c in _all_or_chosen(scorecard, q) for b in c.batters]
        most = max(map(value, lines), default=0)
        if most == 0:
            return f"Nobody has hit a {singular} yet."
        best = [b.name for b in lines if value(b) == most]
        each = " each" if len(best) > 1 else ""
        verb = "have" if len(best) > 1 else "has"
        return f"{_and(best)} {verb} hit the most: {_count(most, singular, kind)}{each}."

    return how_many, who_most


def run_rate(scorecard: Scorecard, q: Question) -> str:
    card = _chosen(scorecard, q)
    verb = "scored" if card.complete else "are scoring"
    return f"{card.batting_team} {verb} at {card.run_rate} runs an over."


def runs_needed(scorecard: Scorecard, q: Question) -> str:
    card = scorecard.current
    if scorecard.result:
        return f"None, the match is over. {scorecard.result}."
    if card.target is None:
        return f"There is no target yet, because {card.batting_team} are still batting first."
    return (
        f"{card.batting_team} need {_count(card.runs_needed, 'run')} from "
        f"{_count(card.balls_left, 'ball')}, which is {card.required_run_rate} an over."
    )


def target(scorecard: Scorecard, q: Question) -> str:
    card = scorecard.current
    if card.target is None:
        return f"There is no target yet, because {card.batting_team} are still batting first."
    return f"The target for {card.batting_team} is {card.target} runs."


def extras(scorecard: Scorecard, q: Question) -> str:
    texts = []
    for card in _all_or_chosen(scorecard, q):
        e = card.extras
        kinds = [(e.wide, "wide"), (e.noball, "no-ball"), (e.bye, "bye"), (e.legbye, "leg bye")]
        listed = ", ".join(f"{n} from {name}s" for n, name in kinds if n)
        texts.append(
            f"{card.batting_team} got {_count(e.total, 'extra')}{f' ({listed})' if listed else ''}."
        )
    return " ".join(texts)


def last_wicket(scorecard: Scorecard, q: Question) -> str:
    for card in reversed(_all_or_chosen(scorecard, q)):
        if card.fall_of_wickets:
            fall = card.fall_of_wickets[-1]
            line = next(b for b in card.batters if b.name == fall.player)
            return (
                f"{fall.player} was the last one out ({line.dismissal}) for {line.runs}. "
                f"{card.batting_team} were {fall.runs}/{fall.wicket} after {fall.overs} overs."
            )
    return "No wicket has fallen yet."


def wickets_down(scorecard: Scorecard, q: Question) -> str:
    texts = []
    for card in _all_or_chosen(scorecard, q):
        left = "" if card.complete else f" and have {10 - card.wickets} left"
        texts.append(f"{card.batting_team} have lost {_count(card.wickets, 'wicket')}{left}.")
    return " ".join(texts)


def current_partnership(scorecard: Scorecard, q: Question) -> str:
    card = _chosen(scorecard, q)
    if not card.partnerships:
        return "No ball has been bowled in this innings yet."
    pair = card.partnerships[-1]
    runs = f"{_count(pair.runs, 'run')} from {_count(pair.balls, 'ball')}"
    if card.striker is None or card.non_striker is None or card.complete:
        return f"The last pair, {_and(pair.batters)}, put on {runs}."
    if set(pair.batters) != {card.striker, card.non_striker}:
        return f"{card.striker} and {card.non_striker} have only just come together."
    return f"{_and(pair.batters)} have put on {runs}."


def biggest_partnership(scorecard: Scorecard, q: Question) -> str:
    pairs = [(p, c) for c in _all_or_chosen(scorecard, q) for p in c.partnerships]
    if not pairs:
        return "There is no partnership yet."
    pair, card = max(pairs, key=lambda item: item[0].runs)
    return (
        f"{_and(pair.batters)} of {card.batting_team}, with "
        f"{_count(pair.runs, 'run')} from {_count(pair.balls, 'ball')}."
    )


def batting_now(scorecard: Scorecard, q: Question) -> str:
    card = scorecard.current
    if scorecard.result:
        return f"Nobody, the match is over. {scorecard.result}."
    there = [name for name in (card.striker, card.non_striker) if name]
    if len(there) == 2:
        return f"{card.striker} is on strike for {card.batting_team}, with {card.non_striker}."
    if there:
        return f"{there[0]} is in for {card.batting_team}, and a new batter is on the way."
    return f"{card.batting_team} are about to start batting."


def batted_first(scorecard: Scorecard, q: Question) -> str | None:
    if q.number != 1:
        return None
    return f"{scorecard.innings[0].batting_team} batted first."


def bowling_now(scorecard: Scorecard, q: Question) -> str:
    card = scorecard.current
    if card.bowler is None:
        return f"{card.bowling_team} are about to start bowling."
    line = next(b for b in card.bowlers if b.name == card.bowler)
    return (
        f"{line.name} of {card.bowling_team} bowled the latest ball. Figures: "
        f"{line.wickets} for {line.runs} in {line.overs} overs."
    )


def overs_left(scorecard: Scorecard, q: Question) -> str:
    card = _chosen(scorecard, q)
    if card.complete:
        return f"The innings of {card.batting_team} is over, after {card.overs} overs."
    left = _count(card.balls_left, "ball")
    return f"{card.batting_team} have {left} left. {card.overs} overs have been bowled."


def result(scorecard: Scorecard, q: Question) -> str:
    if q.innings and "result" in q.words:
        return score(scorecard, q)
    if scorecard.result:
        return f"{scorecard.result}."
    text = f"Nobody has won yet. {_score(scorecard.current)}."
    return f"{text} {runs_needed(scorecard, q)}" if scorecard.current.target else text


def over_runs(scorecard: Scorecard, q: Question) -> str | None:
    texts = [
        f"{c.batting_team} scored {_count(o.runs, 'run')} in over {q.number}"
        for c in _all_or_chosen(scorecard, q)
        for o in c.over_summaries
        if o.over + 1 == q.number
    ]
    if texts:
        return f"{' and '.join(texts)}."
    in_match = 1 <= (q.number or 0) <= scorecard.current.max_balls // 6
    return f"Over {q.number} hasn't been bowled yet." if in_match else None


def score_after(scorecard: Scorecard, q: Question) -> str | None:
    if not 1 <= (q.number or 0) <= scorecard.current.max_balls // 6:
        return None
    overs = _count(q.number, "over")
    texts = []
    for card in _all_or_chosen(scorecard, q):
        if card.legal_balls // 6 >= q.number:
            done = card.over_summaries[: q.number]
            runs, wickets = sum(o.runs for o in done), sum(o.wickets for o in done)
            texts.append(f"{card.batting_team} were {runs}/{wickets} after {overs}.")
        elif card.complete:
            texts.append(f"{card.batting_team} finished on {card.runs}/{card.wickets} before that.")
        else:
            texts.append(f"{card.batting_team} haven't batted {overs} yet.")
    return " ".join(texts)


def dearest_over(scorecard: Scorecard, q: Question) -> str:
    cards = _all_or_chosen(scorecard, q)
    most = max((o.runs for card in cards for o in card.over_summaries), default=0)
    if most == 0:
        return "No runs have been scored yet."
    places, found = [], 0
    for card in cards:
        if best := [str(o.over + 1) for o in card.over_summaries if o.runs == most]:
            word = "over" if len(best) == 1 else "overs"
            places.append(f"{word} {_and(best)} of the {card.batting_team} innings")
            found += len(best)
    each = " each" if found > 1 else ""
    text = f"{_and(places)} cost the most, with {_count(most, 'run')}{each}."
    return text[0].upper() + text[1:]


def _batter(scorecard: Scorecard, name: str) -> BatterLine | None:
    return next((b for c in scorecard.innings for b in c.batters if b.name == name), None)


def _bowler(scorecard: Scorecard, name: str) -> BowlerLine | None:
    return next((b for c in scorecard.innings for b in c.bowlers if b.name == name), None)


def batter_runs(scorecard: Scorecard, name: str) -> str:
    line = _batter(scorecard, name)
    if line is None:
        return f"{name} hasn't batted yet in this match."
    how = f"out ({line.dismissal})" if line.out else "not out"
    return (
        f"{name} has {_count(line.runs, 'run')} from {_count(line.balls, 'ball')}, with "
        f"{_count(line.fours, 'four')} and {_count(line.sixes, 'six', 'sixes')}, and is {how}."
    )


def strike_rate(scorecard: Scorecard, name: str) -> str:
    line = _batter(scorecard, name)
    if line is None or line.balls == 0:
        return f"{name} hasn't faced a ball yet in this match."
    figures = f"{_count(line.runs, 'run')} from {_count(line.balls, 'ball')}"
    return f"{name} has a strike rate of {line.strike_rate}, with {figures}."


def bowler_figures(scorecard: Scorecard, name: str) -> str:
    line = _bowler(scorecard, name)
    if line is None:
        return f"{name} hasn't bowled yet in this match."
    return (
        f"{name} has taken {_count(line.wickets, 'wicket')} for {_count(line.runs, 'run')} in "
        f"{line.overs} overs, an economy of {line.economy}."
    )


@dataclass(frozen=True)
class Rule:
    answer: Callable[[Scorecard, Question], str | None] | None
    needs: tuple[set[str], ...]  # at least one word from every group
    also: set[str] = field(default_factory=set)  # words that may be there too
    player: Callable[[Scorecard, str], str] | None = None  # for questions about one player
    number: bool = False


def _rules() -> list[Rule]:
    rules = [
        Rule(None, ({"rate"}, {"strike"}), {"score", "scored"}, player=strike_rate),
        Rule(None, ({"wickets", "economy", "given", "bowling", "bowled", "figures"},),
             {"taken", "runs", "overs", "balls", "bowler", "rate"}, player=bowler_figures),
        Rule(None, ({"runs", "score", "scored", "out", "batting", "balls", "sixes", "fours",
                     "boundaries"},),
             {"hit", "faced", "still", "not"}, player=batter_runs),
        Rule(over_runs, ({"over"},), {"runs", "scored", "came", "score", "given", "were"},
             number=True),
        Rule(score_after, ({"after"}, {"score", "total", "runs"}, {"over", "overs"}),
             {"scored", "wickets"}, number=True),
        Rule(dearest_over, ({"most", "costliest"}, {"over"},
                            {"runs", "cost", "costliest", "expensive"}),
             {"scored", "given", "bowled", "had"}),
        Rule(runs_needed, ({"need"},), {"runs", "rate", "win", "balls", "left", "more", "score"}),
        Rule(runs_needed, ({"runs"}, {"left", "more"}), {"win"}),
        Rule(target, ({"target"},), {"set", "score", "runs", "total"}),
        Rule(run_rate, ({"rate"},), {"runs", "score"}),
        Rule(biggest_partnership, ({"most"}, {"partnership"}), {"runs"}),
        Rule(current_partnership, ({"partnership"},), {"runs", "last"}),
        Rule(last_wicket, ({"last"}, {"wickets", "out"}), {"batter", "fell", "fall", "over"}),
        Rule(most_wickets, ({"most"}, {"wickets", "bowler", "bowling", "taken"}),
             {"figures", "bowled"}),
        Rule(top_scorer, ({"most"}, {"scorer", "runs", "batter", "score", "scored", "batting"}),
             {"hit", "individual", "name"}),
        Rule(extras, ({"extras", "wides"},), {"total", "given", "bowled", "runs", "scored"}),
        Rule(wickets_down, ({"wickets"},), {"down", "lost", "fallen", "fell", "gone", "left",
                                            "total"}),
        Rule(overs_left, ({"overs", "balls"}, {"left", "bowled", "gone", "completed", "over"}),
             {"innings", "more"}),
        Rule(batted_first, ({"batting"},), number=True),
        Rule(batting_now, ({"batting", "crease", "strike", "striker", "facing", "batter"},),
             {"middle", "at", "still", "out", "balls"}),
        Rule(bowling_now, ({"bowling", "bowler"},), {"over", "balls", "last"}),
        Rule(result, ({"win", "result", "ahead"},), {"over"}),
        Rule(score, ({"score", "total", "scoreline"},), {"runs", "wickets", "last", "update",
                                                        "scored", "innings"}),
    ]  # fmt: skip
    for kind in ("sixes", "fours", "boundaries"):
        how_many, who_most = _boundaries(kind)
        rules.append(Rule(who_most, ({"most"}, {kind}), {"hit", "batter", "scored"}))
        rules.append(Rule(how_many, ({kind},), {"hit", "total", "scored", "number"}))
    return rules


RULES = _rules()
