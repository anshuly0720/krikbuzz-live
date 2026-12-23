/** Simulated matches with their scorecards, made by backend/scripts/web_fixture.py. */
import type { Scorecard, Setup } from "@/lib/scorecard";
import type { Ball, OverRef } from "@/lib/types";

import raw from "./fixtures/matches.json";

export type SampleMatch = {
  seed: number;
  setup: Setup;
  balls: Ball[];
  cards: Record<string, Scorecard>; // number of balls bowled -> scorecard
  openOvers: (OverRef | null)[]; // number of balls bowled -> over that can be predicted
};

export const MATCHES = raw as unknown as SampleMatch[];
