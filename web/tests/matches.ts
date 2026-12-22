/** Simulated matches with their scorecards, made by backend/scripts/web_fixture.py. */
import type { Scorecard, Setup } from "@/lib/scorecard";
import type { Ball } from "@/lib/types";

import raw from "./fixtures/matches.json";

export type SampleMatch = {
  seed: number;
  setup: Setup;
  balls: Ball[];
  cards: Record<string, Scorecard>; // number of balls bowled -> scorecard
};

export const MATCHES = raw as unknown as SampleMatch[];
