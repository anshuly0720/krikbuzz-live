import { describe, expect, it } from "vitest";

import { buildScorecard, round2 } from "@/lib/scorecard";

import { MATCHES } from "./matches";

describe.each(MATCHES)("simulated match $seed", ({ setup, balls, cards }) => {
  it("has exactly the scorecard that the server works out", () => {
    for (const [count, expected] of Object.entries(cards)) {
      expect(buildScorecard(balls.slice(0, Number(count)), setup)).toEqual(expected);
    }
  });

  it("agrees with the score sent along with every ball", () => {
    balls.forEach((ball, i) => {
      const card = buildScorecard(balls.slice(0, i + 1), setup).innings[ball.innings - 1];
      expect(card).toMatchObject(ball.score);
    });
  });
});

it("rounds like Python, so the browser and the server show the same rate", () => {
  // [runs, balls, what Python's round(runs * 6 / balls, 2) gives]
  const rates = [[1, 80, 0.07], [3, 80, 0.23], [13, 80, 0.97], [1, 48, 0.12], [3, 48, 0.38]];
  for (const [runs, balls, rate] of rates) expect(round2(runs * 6, balls)).toBe(rate);
});
