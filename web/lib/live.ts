/** What the match screen knows, and how each message changes it. Pure functions, no network. */
import { buildScorecard, type Setup } from "@/lib/scorecard";
import type { Ball, MatchInfo } from "@/lib/types";

export type LiveState = {
  match: MatchInfo | null;
  balls: Ball[]; // of the match being played now, oldest first
  lastSeq: number;
  viewers: number | null;
  lastResult: string | null; // how the previous match ended
};

export const EMPTY: LiveState = {
  match: null,
  balls: [],
  lastSeq: 0,
  viewers: null,
  lastResult: null,
};

export type Action =
  | { type: "loaded"; match: MatchInfo; balls: Ball[] }
  | { type: "match"; match: MatchInfo }
  | { type: "balls"; balls: Ball[] }
  | { type: "viewers"; count: number };

/** Null while we don't know who bats first in this match (a new one has just started). */
export function setupOf(match: MatchInfo | null, loop: number | undefined): Setup | null {
  if (!match?.battingFirst || (loop !== undefined && match.loop !== loop)) return null;
  return {
    battingFirst: match.battingFirst,
    battingSecond: match.battingFirst === match.teamA ? match.teamB : match.teamA,
    overs: match.oversPerInnings,
  };
}

function addBalls(state: LiveState, balls: Ball[]): LiveState {
  let { lastSeq, lastResult } = state;
  let current = [...state.balls];
  for (const ball of balls) {
    if (ball.seq <= lastSeq) continue; // we have it already
    lastSeq = ball.seq;
    const loop = current.at(-1)?.loop;
    if (loop !== undefined && ball.loop !== loop) {
      // A new match has started. Keep the old result: fans want to read it.
      const setup = setupOf(state.match, loop);
      lastResult = setup && buildScorecard(current, setup).result;
      current = [];
    }
    current.push(ball);
  }
  return lastSeq === state.lastSeq ? state : { ...state, balls: current, lastSeq, lastResult };
}

export function reduce(state: LiveState, action: Action): LiveState {
  switch (action.type) {
    case "loaded":
      return addBalls({ ...EMPTY, match: action.match, viewers: state.viewers }, action.balls);
    case "match":
      return { ...state, match: action.match };
    case "balls":
      return addBalls(state, action.balls);
    case "viewers":
      return { ...state, viewers: action.count };
  }
}
