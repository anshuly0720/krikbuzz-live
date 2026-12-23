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

describe("commentary", () => {
  const seq = balls[3].seq;
  const waiting = { ...balls[3], commentary: null, commentarySource: null };
  const start = reduce(EMPTY, {
    type: "loaded",
    match,
    balls: [...balls.slice(0, 3), waiting, balls[4]],
  });
  const lineOf = (state: LiveState) => state.balls.find((b) => b.seq === seq)?.commentary;

  it("can arrive after its ball", () => {
    const line = { ballSeq: seq, text: "What a shot!", source: "ai" as const };
    const state = reduce(start, { type: "commentary", line });
    expect(lineOf(start)).toBeNull();
    expect(lineOf(state)).toBe("What a shot!");
    expect(seqs(state)).toEqual(seqs(start));
  });

  it("is picked up when a ball is loaded again, for example after a tunnel", () => {
    const again = { ...waiting, commentary: "Back again!", commentarySource: "ai" as const };
    const state = reduce(start, { type: "balls", balls: [again, balls[4]] });
    expect(lineOf(state)).toBe("Back again!");
    expect(seqs(state)).toEqual(seqs(start));
    // A line we already show is never taken away or changed
    const without = reduce(state, { type: "balls", balls: [waiting] });
    expect(without).toBe(state);
  });
});

describe("summaries", () => {
  const summary = (loop: number, innings: number, source: "ai" | "prepared") => ({
    loop,
    innings,
    headline: `${source} ${loop}.${innings}`,
    highlights: ["a", "b", "c"],
    source,
  });

  it("are kept newest first, and the AI's version replaces the first one", () => {
    let state = reduce(EMPTY, { type: "summaries", summaries: [summary(7, 1, "prepared")] });
    state = reduce(state, { type: "summaries", summaries: [summary(6, 2, "ai")] });
    state = reduce(state, { type: "summaries", summaries: [summary(7, 1, "ai")] });
    expect(state.summaries.map((s) => s.headline)).toEqual(["ai 7.1", "ai 6.2"]);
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

describe("chat", () => {
  const message = (id: number) => ({ id, userId: 1, name: "Asha", text: `message ${id}`, ts: id });
  const ids = (state: LiveState) => state.chat?.map((m) => m.id);

  it("shows each message once, in order, wherever it comes from", () => {
    let state = reduce(EMPTY, { type: "chat", messages: [message(3)] }); // live, before...
    state = reduce(state, { type: "chat", messages: [message(1), message(2), message(3)] }); // ...the history
    state = reduce(state, { type: "chat", messages: [message(4)] }); // our own answer...
    state = reduce(state, { type: "chat", messages: [message(4)] }); // ...and its live copy
    expect(ids(state)).toEqual([1, 2, 3, 4]);
  });

  it("keeps the latest 200 and survives a reload of the match", () => {
    const many = Array.from({ length: 250 }, (_, i) => message(i + 1));
    const state = reduce(EMPTY, { type: "chat", messages: many });
    expect(ids(state)).toHaveLength(200);
    expect(ids(state)!.at(-1)).toBe(250);
    const again = reduce(state, { type: "loaded", match, balls: balls.slice(0, 2) });
    expect(ids(again)).toHaveLength(200);
    expect(seqs(again)).toEqual([1, 2]);
  });
});
