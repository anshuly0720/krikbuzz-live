import { describe, expect, it } from "vitest";

import { EMPTY, reduce, setupOf, type LiveState } from "@/lib/live";
import type { Ball, MatchInfo } from "@/lib/types";

import { MATCHES } from "./matches";

const { setup, balls } = MATCHES[0];

const match = {
  id: "demo",
  teamA: setup.battingSecond,
  teamB: setup.battingFirst,
  oversPerInnings: 3,
  loop: 1,
  battingFirst: setup.battingFirst,
} as MatchInfo;

const seqs = (state: LiveState) => state.balls.map((b) => b.seq);
const loaded = (count: number) => reduce(EMPTY, { type: "loaded", match, balls: balls.slice(0, count) });
const nextMatch = (seq: number): Ball => ({ ...balls[0], seq, loop: 2 });

describe("balls", () => {
  it("are added in order, and one we already have changes nothing", () => {
    const state = loaded(5);
    const same = reduce(state, { type: "balls", balls: balls.slice(2, 5) });
    expect(same).toBe(state); // not even a new object, so nothing is drawn again
    const more = reduce(state, { type: "balls", balls: balls.slice(3, 8) });
    expect(seqs(more)).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
    expect(more.lastSeq).toBe(8);
    expect(seqs(state)).toHaveLength(5); // the old state is untouched
  });

  it("of a new match replace the old ones, and the old result stays readable", () => {
    const end = balls.length;
    const state = reduce(loaded(end), { type: "balls", balls: [nextMatch(end + 1)] });
    expect(seqs(state)).toEqual([end + 1]);
    expect(state.lastResult).toMatch(/won by/);
  });

  it("of a new match can arrive together with the end of the old one", () => {
    const end = balls.length;
    const missed = [...balls.slice(end - 3), nextMatch(end + 1), nextMatch(end + 2)];
    const state = reduce(loaded(end - 3), { type: "balls", balls: missed });
    expect(seqs(state)).toEqual([end + 1, end + 2]);
    expect(state.lastResult).toMatch(/won by/);
  });
});

describe("setupOf", () => {
  it("names both teams, whoever bats first", () => {
    expect(setupOf(match, 1)).toMatchObject(setup);
  });

  it("is null until the toss of a new match is known", () => {
    expect(setupOf(match, 2)).toBeNull();
    expect(setupOf(null, 1)).toBeNull();
  });
});
