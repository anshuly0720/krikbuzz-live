import { expect, it } from "vitest";

import { ballsUntilNextOver, nextOpenOver, overProgress } from "@/lib/predictions";
import { buildScorecard } from "@/lib/scorecard";

import { MATCHES } from "./matches";

it.each(MATCHES)("knows which over is open, like the server (match $seed)", (match) => {
  match.openOvers.forEach((expected, count) => {
    const card = buildScorecard(match.balls.slice(0, count), match.setup);
    expect(nextOpenOver(card)).toEqual(expected);
  });
});

it.each(MATCHES)("counts down to the moment an over closes (match $seed)", (match) => {
  match.balls.forEach((ball, i) => {
    const card = buildScorecard(match.balls.slice(0, i + 1), match.setup).innings[ball.innings - 1];
    if (card.complete) return;
    const left = ballsUntilNextOver(card);
    const next = match.balls.slice(i + 1);
    const start = next.findIndex((b) => b.over !== ball.over || b.innings !== ball.innings);
    if (start < 0) return;
    if (next[start].innings === ball.innings)
      expect(next.slice(0, start).filter((b) => b.isLegal)).toHaveLength(left);
  });
});

it("follows the runs of an over while it is bowled", () => {
  const { balls, setup } = MATCHES[0];
  const first = balls.filter((b) => b.innings === 1 && b.over === 0);
  const during = buildScorecard(first.slice(0, 3), setup);
  const runs = (list: typeof balls) => list.reduce((sum, b) => sum + b.runs, 0);
  expect(overProgress(during, { innings: 1, over: 0 })).toEqual({ runs: runs(first.slice(0, 3)), finished: false });
  expect(overProgress(during, { innings: 1, over: 1 })).toBeNull();
  expect(overProgress(during, { innings: 2, over: 0 })).toBeNull();
  const after = buildScorecard(first, setup);
  expect(overProgress(after, { innings: 1, over: 0 })).toEqual({ runs: runs(first), finished: true });
});
