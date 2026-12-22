/**
 * Works out the full scorecard from the balls.
 *
 * This is the TypeScript twin of fold() in backend/app/cricket/fold.py. The browser already
 * has every ball, so it can keep the batting and bowling figures up to date by itself instead
 * of asking the server again after every ball, and it can do so offline.
 * tests/scorecard.test.ts compares it with scorecards made by the Python version.
 */
import type { Ball } from "@/lib/types";

const BALLS_PER_OVER = 6;
const MAX_WICKETS = 10;

export type Setup = { battingFirst: string; battingSecond: string; overs: number };

export type BatterLine = {
  name: string;
  runs: number;
  balls: number;
  fours: number;
  sixes: number;
  out: boolean;
  dismissal: string | null;
  strikeRate: number;
};

export type BowlerLine = {
  name: string;
  legalBalls: number;
  runs: number;
  wickets: number;
  overs: string;
  economy: number;
};

export type InningsCard = {
  innings: number;
  battingTeam: string;
  bowlingTeam: string;
  maxBalls: number;
  target: number | null;
  runs: number;
  wickets: number;
  legalBalls: number;
  extras: { wide: number; noball: number; bye: number; legbye: number; total: number };
  batters: BatterLine[];
  bowlers: BowlerLine[];
  fallOfWickets: { wicket: number; runs: number; overs: string; player: string }[];
  partnerships: { batters: string[]; runs: number; balls: number }[];
  overSummaries: { over: number; runs: number; wickets: number }[];
  striker: string | null; // who faces the next ball; null = a new batter is walking in
  nonStriker: string | null;
  bowler: string | null;
  overs: string;
  runRate: number;
  ballsLeft: number;
  runsNeeded: number | null;
  requiredRunRate: number | null;
  complete: boolean;
};

export type Scorecard = { innings: InningsCard[]; result: string | null };

export const oversText = (legalBalls: number) =>
  `${Math.floor(legalBalls / BALLS_PER_OVER)}.${legalBalls % BALLS_PER_OVER}`;

/** Two decimals, rounded exactly like Python's round(), so both sides show the same rate. */
export function round2(numerator: number, denominator: number): number {
  if (denominator === 0) return 0;
  const value = numerator / denominator;
  // Eighths (.125, .375, ...) lie exactly in the middle. Python picks the even digit then,
  // while toFixed() always rounds up. In all other cases the two agree.
  if (Number.isInteger(value * 8) && !Number.isInteger(value * 4)) {
    const below = Math.floor(value * 100);
    return (below % 2 === 0 ? below : below + 1) / 100;
  }
  return Number(value.toFixed(2));
}

const perOver = (runs: number, balls: number) => round2(runs * BALLS_PER_OVER, balls);

/** The numbers that follow from the others. */
function finish(card: InningsCard): void {
  card.overs = oversText(card.legalBalls);
  card.runRate = perOver(card.runs, card.legalBalls);
  card.ballsLeft = card.maxBalls - card.legalBalls;
  card.runsNeeded = card.target === null ? null : Math.max(0, card.target - card.runs);
  card.requiredRunRate =
    card.runsNeeded === null || card.ballsLeft === 0
      ? null
      : perOver(card.runsNeeded, card.ballsLeft);
  card.complete =
    card.wickets === MAX_WICKETS || card.ballsLeft === 0 || card.runsNeeded === 0;
}

function newInnings(setup: Setup, innings: number, target: number | null): InningsCard {
  const first = innings === 1;
  const card = {
    innings,
    battingTeam: first ? setup.battingFirst : setup.battingSecond,
    bowlingTeam: first ? setup.battingSecond : setup.battingFirst,
    maxBalls: setup.overs * BALLS_PER_OVER,
    target,
    runs: 0,
    wickets: 0,
    legalBalls: 0,
    extras: { wide: 0, noball: 0, bye: 0, legbye: 0, total: 0 },
    batters: [],
    bowlers: [],
    fallOfWickets: [],
    partnerships: [],
    overSummaries: [],
    striker: null,
    nonStriker: null,
    bowler: null,
  } as unknown as InningsCard; // finish() adds the rest
  finish(card);
  return card;
}

/** Who is [on strike, at the other end] after this ball. */
function nextPair(ball: Ball): [string | null, string | null] {
  let ran = ball.batRuns;
  if (ball.extrasType === "wide") ran = ball.extras - 1; // nobody ran the penalty run
  if (ball.extrasType === "bye" || ball.extrasType === "legbye") ran = ball.extras;

  let pair: [string | null, string | null] = [ball.batter, ball.nonStriker];
  if (ran % 2 === 1) pair = [pair[1], pair[0]];
  if (ball.wicket) {
    const out = ball.wicket.playerOut;
    pair = [pair[0] === out ? null : pair[0], pair[1] === out ? null : pair[1]];
  }
  if (ball.isLegal && ball.ball === BALLS_PER_OVER) pair = [pair[1], pair[0]];
  return pair;
}

function dismissal(ball: Ball): string {
  const { kind, fielder } = ball.wicket!;
  if (kind === "run out") return `run out (${fielder})`;
  const prefix = { caught: `c ${fielder} `, stumped: `st ${fielder} `, lbw: "lbw " }[kind] ?? "";
  return `${prefix}b ${ball.bowler}`;
}

function batterLine(card: InningsCard, name: string): BatterLine {
  let line = card.batters.find((b) => b.name === name);
  if (!line) {
    line = {
      name,
      runs: 0,
      balls: 0,
      fours: 0,
      sixes: 0,
      out: false,
      dismissal: null,
      strikeRate: 0,
    };
    card.batters.push(line);
  }
  return line;
}

function bowlerLine(card: InningsCard, name: string): BowlerLine {
  let line = card.bowlers.find((b) => b.name === name);
  if (!line) {
    line = { name, legalBalls: 0, runs: 0, wickets: 0, overs: "0.0", economy: 0 };
    card.bowlers.push(line);
  }
  return line;
}

function add(card: InningsCard, ball: Ball): void {
  const batter = batterLine(card, ball.batter);
  batterLine(card, ball.nonStriker);
  const bowler = bowlerLine(card, ball.bowler);
  const faced = ball.extrasType === "wide" ? 0 : 1; // a no-ball counts as faced, a wide doesn't

  card.runs += ball.runs;
  card.legalBalls += ball.isLegal ? 1 : 0;
  if (ball.extrasType) {
    card.extras[ball.extrasType] += ball.extras;
    card.extras.total += ball.extras;
  }

  batter.runs += ball.batRuns;
  batter.balls += faced;
  batter.fours += ball.batRuns === 4 ? 1 : 0;
  batter.sixes += ball.batRuns === 6 ? 1 : 0;
  batter.strikeRate = round2(batter.runs * 100, batter.balls);

  // Byes and leg-byes are not the bowler's fault
  const isBye = ball.extrasType === "bye" || ball.extrasType === "legbye";
  bowler.runs += isBye ? ball.batRuns : ball.runs;
  bowler.legalBalls += ball.isLegal ? 1 : 0;

  let over = card.overSummaries.at(-1);
  if (over?.over !== ball.over) {
    over = { over: ball.over, runs: 0, wickets: 0 };
    card.overSummaries.push(over);
  }
  over!.runs += ball.runs;

  let pair = card.partnerships.at(-1);
  if (!pair?.batters.includes(ball.batter) || !pair.batters.includes(ball.nonStriker)) {
    pair = { batters: [ball.batter, ball.nonStriker], runs: 0, balls: 0 };
    card.partnerships.push(pair);
  }
  pair.runs += ball.runs;
  pair.balls += faced;

  if (ball.wicket) {
    card.wickets += 1;
    over!.wickets += 1;
    bowler.wickets += ball.wicket.kind === "run out" ? 0 : 1;
    const out = batterLine(card, ball.wicket.playerOut);
    out.out = true;
    out.dismissal = dismissal(ball);
    card.fallOfWickets.push({
      wicket: card.wickets,
      runs: card.runs,
      overs: oversText(card.legalBalls),
      player: out.name,
    });
  }

  bowler.overs = oversText(bowler.legalBalls);
  bowler.economy = perOver(bowler.runs, bowler.legalBalls);
  [card.striker, card.nonStriker] = nextPair(ball);
  card.bowler = ball.bowler;
  finish(card);
}

function matchResult(first: InningsCard, second: InningsCard): string {
  const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
  if (second.runs > first.runs)
    return `${second.battingTeam} won by ${count(MAX_WICKETS - second.wickets, "wicket")}`;
  if (second.runs === first.runs) return "Match tied";
  return `${first.battingTeam} won by ${count(first.runs - second.runs, "run")}`;
}

/** Build the scorecard from every ball of one match, in order. */
export function buildScorecard(balls: Ball[], setup: Setup): Scorecard {
  const innings = [newInnings(setup, 1, null)];
  let result: string | null = null;
  for (const ball of balls) {
    const card = innings.at(-1)!;
    add(card, ball);
    if (!card.complete) continue;
    if (card.innings === 1) innings.push(newInnings(setup, 2, card.runs + 1));
    else result = matchResult(innings[0], card);
  }
  return { innings, result };
}
