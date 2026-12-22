"use client";

import { useMemo } from "react";

import BallFeed from "@/components/BallFeed";
import { BoardDetails, ScoreStrip } from "@/components/Scoreboard";
import ScorecardTables from "@/components/ScorecardTables";
import Tabs from "@/components/Tabs";
import { useLiveMatch } from "@/hooks/useLiveMatch";
import { announcement } from "@/lib/describe";
import { setupOf } from "@/lib/live";
import { buildScorecard } from "@/lib/scorecard";

/** Same shape as the real screen, so nothing jumps when the data arrives. */
function Loading() {
  return (
    <div aria-busy="true" className="lg:grid lg:grid-cols-[25rem_1fr] lg:gap-6 lg:p-6">
      <p className="sr-only" role="status">
        Loading the match
      </p>
      <div className="space-y-4 bg-board p-4 text-chalk lg:rounded-lg">
        <div className="bone h-6 w-48" />
        <div className="bone h-12 w-40" />
        <div className="bone h-5 w-64" />
        <div className="bone h-24 w-full" />
        <div className="bone h-16 w-full" />
      </div>
      <div className="space-y-5 bg-panel p-4 lg:rounded-lg">
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <div key={i} className="bone h-10 w-full" />
        ))}
      </div>
    </div>
  );
}

export default function MatchCentre({ matchId }: { matchId: string }) {
  const live = useLiveMatch(matchId);
  const { match, balls } = live;
  const setup = setupOf(match, balls.at(-1)?.loop);
  // While the toss of a new match is unknown (a moment), the old names would be wrong
  const names = setup ?? { battingFirst: "…", battingSecond: "…", overs: match?.oversPerInnings ?? 20 };
  const { battingFirst, battingSecond, overs } = names;
  const scorecard = useMemo(
    () => buildScorecard(balls, { battingFirst, battingSecond, overs }),
    [balls, battingFirst, battingSecond, overs],
  );
  const newest = balls.at(-1);

  if (!live.loaded && live.error) {
    return (
      <main id="content" className="mx-auto max-w-xl p-6">
        <h1 className="text-2xl font-bold">The match didn&apos;t load</h1>
        <p role="alert" className="mt-2 text-muted">
          {live.error}
        </p>
        <button
          type="button"
          onClick={live.reload}
          className="mt-5 min-h-12 rounded bg-board px-5 font-semibold text-chalk"
        >
          Try again
        </button>
      </main>
    );
  }

  return (
    <main id="content" className="mx-auto max-w-6xl">
      <h1 className="sr-only">{match ? `${match.title}, live` : "Live match"}</h1>
      {!live.loaded ? (
        <Loading />
      ) : (
        <div className="lg:grid lg:grid-cols-[25rem_1fr] lg:items-start lg:gap-6 lg:p-6">
          {/* On a phone this wrapper disappears, so the strip can stick to the whole page */}
          <div className="contents lg:sticky lg:top-6 lg:block">
            <ScoreStrip live={live} scorecard={scorecard} />
            <BoardDetails live={live} scorecard={scorecard} />
          </div>
          <Tabs
            label="Match"
            tabs={[
              { id: "live", label: "Ball by ball", content: <BallFeed balls={balls} setup={setup} /> },
              { id: "card", label: "Scorecard", content: <ScorecardTables scorecard={scorecard} /> },
            ]}
          />
        </div>
      )}
      <p className="sr-only" aria-live="polite">
        {newest && announcement(newest)}
      </p>
    </main>
  );
}
