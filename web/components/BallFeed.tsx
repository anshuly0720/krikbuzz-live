"use client";

import { useMemo, useState } from "react";

import BallChip from "@/components/BallChip";
import { ballNumber, describeBall } from "@/lib/describe";
import type { Setup } from "@/lib/scorecard";
import type { Ball } from "@/lib/types";

type Over = { key: string; innings: number; over: number; balls: Ball[] };

const OVERS_SHOWN = 4;

/** Balls grouped by over, the newest over and the newest ball first. */
function groupByOver(balls: Ball[]): Over[] {
  const overs: Over[] = [];
  for (const ball of balls) {
    const key = `${ball.innings}-${ball.over}`;
    if (overs.at(-1)?.key !== key) {
      overs.push({ key, innings: ball.innings, over: ball.over, balls: [] });
    }
    overs.at(-1)!.balls.unshift(ball);
  }
  return overs.reverse();
}

function BallRow({ ball }: { ball: Ball }) {
  const big = ball.wicket || ball.batRuns >= 4;
  return (
    <li
      className={`grid grid-cols-[2.5rem_2.5rem_1fr] items-start justify-items-start gap-x-2 px-4 py-3 ${ball.wicket ? "bg-out-soft" : ""}`}
    >
      <span className="pt-1.5 font-board text-xl leading-none tabular-nums text-muted">
        {ballNumber(ball)}
      </span>
      <BallChip ball={ball} />
      <span className="min-w-0 pt-1">
        <span className={big ? "text-lg font-bold leading-snug" : "leading-snug"}>
          {ball.commentary ?? describeBall(ball)}
        </span>
        <span className="block text-sm text-muted">
          {ball.bowler} to {ball.batter}
        </span>
      </span>
    </li>
  );
}

export default function BallFeed({ balls, setup }: { balls: Ball[]; setup: Setup | null }) {
  const [shown, setShown] = useState(OVERS_SHOWN);
  const overs = useMemo(() => groupByOver(balls), [balls]);

  if (overs.length === 0) return <p className="p-4 text-muted">The first ball is on its way.</p>;

  const team = (innings: number) =>
    setup && (innings === 1 ? setup.battingFirst : setup.battingSecond);

  return (
    <div>
      <p className="px-4 py-2 text-sm text-muted">
        Commentary by AI, which is told only what happened on each ball.
      </p>
      {overs.slice(0, shown).map(({ key, innings, over, balls: inOver }) => {
        const { runs, wickets } = inOver[0].score;
        const scored = inOver.reduce((sum, ball) => sum + ball.runs, 0);
        return (
          <section key={key} aria-labelledby={`over-${key}`}>
            <h3
              id={`over-${key}`}
              className="flex justify-between gap-3 border-y border-line bg-page px-4 py-2 text-sm"
            >
              <span>
                <b>Over {over + 1}</b>, {scored} {scored === 1 ? "run" : "runs"}
              </span>
              <span className="truncate text-muted">
                {team(innings)} {runs}/{wickets}
              </span>
            </h3>
            <ol className="divide-y divide-line">
              {inOver.map((ball) => (
                <BallRow key={ball.seq} ball={ball} />
              ))}
            </ol>
          </section>
        );
      })}
      {overs.length > shown && (
        <button
          type="button"
          onClick={() => setShown(shown + OVERS_SHOWN * 2)}
          className="min-h-12 w-full border-t border-line font-semibold text-link hover:bg-page"
        >
          Show earlier overs
        </button>
      )}
    </div>
  );
}
