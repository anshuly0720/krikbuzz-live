import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { spoken } from "@/hooks/useVoice";
import { EMPTY, reduce } from "@/lib/live";
import { saveMatch, savedMatch } from "@/lib/saved";
import type { MatchInfo } from "@/lib/types";

import { MATCHES } from "./matches";

const { setup, balls } = MATCHES[0];
const match: MatchInfo = {
  id: "demo",
  title: "Monsoon Mavericks vs Desert Dynamos",
  teamA: setup.battingFirst,
  teamB: setup.battingSecond,
  oversPerInnings: setup.overs,
  status: "live",
  loop: balls[0].loop,
  battingFirst: setup.battingFirst,
};
const state = reduce(EMPTY, { type: "loaded", match, balls: balls.slice(0, 30) });

describe("the copy for reading without a connection", () => {
  let store: Record<string, string>;

  beforeEach(() => {
    store = {};
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => store[key] ?? null,
      setItem: (key: string, value: string) => (store[key] = value),
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("comes back exactly as it was, but without the number of viewers", () => {
    saveMatch("demo", { ...state, viewers: 12 });
    const copy = savedMatch("demo");
    expect(reduce(EMPTY, { type: "saved", state: copy! })).toEqual(state);
  });

  it("is replaced by the real match as soon as there is a connection", () => {
    saveMatch("demo", state);
    const old = reduce(EMPTY, { type: "saved", state: savedMatch("demo")! });
    const fresh = reduce(old, { type: "loaded", match, balls });
    expect(fresh.lastSeq).toBe(balls.at(-1)!.seq);
  });

  it("is null when there is none, when it is damaged, or when storage is blocked", () => {
    expect(savedMatch("demo")).toBeNull();
    saveMatch("demo", EMPTY); // nothing worth keeping
    expect(savedMatch("demo")).toBeNull();
    saveMatch("demo", state);
    for (const key in store) store[key] = store[key].slice(0, 50);
    expect(savedMatch("demo")).toBeNull();
    vi.stubGlobal("localStorage", undefined);
    expect(() => saveMatch("demo", state)).not.toThrow();
    expect(savedMatch("demo")).toBeNull();
  });
});

it("reads a score aloud like a commentator", () => {
  expect(spoken("They were 74/4 after 10.3 overs.")).toBe("They were 74 for 4 after 10.3 overs.");
});
