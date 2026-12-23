/** The rules of the prediction game, like backend/app/cricket/overs.py. The server decides. */
import type { InningsCard, Scorecard } from "@/lib/scorecard";
import type { Bucket, OverRef } from "@/lib/types";

const BALLS_PER_OVER = 6;

export const BUCKETS: { id: Bucket; label: string }[] = [
  { id: "0-5", label: "0 to 5" },
  { id: "6-10", label: "6 to 10" },
  { id: "11+", label: "11 or more" },
];

export const bucketLabel = (bucket: Bucket) => BUCKETS.find((b) => b.id === bucket)!.label;

/** The first over that hasn't started, or null if there is none left in this match. */
export function nextOpenOver({ innings, result }: Scorecard): OverRef | null {
  if (result) return null;
  const card = innings.at(-1)!;
  let over = Math.floor(card.legalBalls / BALLS_PER_OVER);
  if (card.overSummaries.at(-1)?.over === over) over += 1; // this over is already being bowled
  if (over < card.maxBalls / BALLS_PER_OVER) return { innings: card.innings, over };
  return card.innings === 1 ? { innings: 2, over: 0 } : null;
}

/** Legal balls until the next over starts. 0 = it starts with the very next ball. */
export function ballsUntilNextOver(card: InningsCard): number {
  const bowled = card.legalBalls % BALLS_PER_OVER;
  const underWay = card.overSummaries.at(-1)?.over === Math.floor(card.legalBalls / BALLS_PER_OVER);
  return underWay ? BALLS_PER_OVER - bowled : 0;
}

/** Runs in an over that has started, and whether it is over. Null if it hasn't. */
export function overProgress(scorecard: Scorecard, { innings, over }: OverRef) {
  const card = scorecard.innings[innings - 1];
  const summary = card?.overSummaries.find((o) => o.over === over);
  if (!card || !summary) return null;
  const finished = card.complete || over < Math.floor(card.legalBalls / BALLS_PER_OVER);
  return { runs: summary.runs, finished };
}

/** Changes whenever an over ends: the moment to ask the server for new points. */
export function finishedOvers({ innings }: Scorecard): string {
  const last = innings.at(-1)!;
  return `${last.innings}.${Math.floor(last.legalBalls / BALLS_PER_OVER)}.${last.complete}`;
}
