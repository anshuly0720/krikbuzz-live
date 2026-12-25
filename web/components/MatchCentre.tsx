"use client";

import { useMemo, useState } from "react";

import AskPanel from "@/components/AskPanel";
import BallFeed from "@/components/BallFeed";
import ChatPanel from "@/components/ChatPanel";
import LeaderboardPanel from "@/components/LeaderboardPanel";
import PredictPanel from "@/components/PredictPanel";
import { BoardDetails, ScoreStrip } from "@/components/Scoreboard";
import ScorecardTables from "@/components/ScorecardTables";
import SummaryCard from "@/components/SummaryCard";
import Tabs, { type Tab } from "@/components/Tabs";
import WicketAlerts from "@/components/WicketAlerts";
import { useHashTab } from "@/hooks/useHashTab";
import { useLiveMatch } from "@/hooks/useLiveMatch";
import { usePredictions } from "@/hooks/usePredictions";
import { announcement } from "@/lib/describe";
import { setupOf } from "@/lib/live";
import { finishedOvers } from "@/lib/predictions";
import { buildScorecard } from "@/lib/scorecard";
import { useSession } from "@/lib/session";

const TABS = ["live", "ask", "predict", "chat", "leaders", "card"];

/** Same shape as the real screen, so nothing jumps when the data arrives. */
function Loading() {
  return (
    <div aria-busy="true" className="lg:grid lg:grid-cols-[25rem_1fr] lg:gap-6 lg:p-6">
      <p className="sr-only" role="status">
        Loading the match
      </p>
      <div className="min-h-[30rem] space-y-4 bg-board p-4 text-chalk lg:rounded-lg">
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
  const session = useSession();
  const mine = usePredictions(matchId, session, `${newest?.loop}.${finishedOvers(scorecard)}`);
  const [tab, selectTab] = useHashTab(TABS);

  // Messages that arrive while another tab is open are counted on the Chat tab
  const [readUntil, setReadUntil] = useState<number | null>(null);
  const newestMessage = live.chat?.at(-1)?.id ?? 0;
  if (live.chat && (readUntil === null || tab === "chat") && readUntil !== newestMessage) {
    setReadUntil(newestMessage);
  }
  const unread = live.chat?.filter((message) => message.id > (readUntil ?? 0)).length ?? 0;

  const tabs: Tab[] = [
    {
      id: "live",
      label: "Balls",
      content: (
        <>
          <WicketAlerts matchId={matchId} session={session} />
          <SummaryCard
            summaries={live.summaries}
            loop={newest?.loop}
            innings={scorecard.innings.length}
          />
          <BallFeed balls={balls} setup={setup} />
        </>
      ),
    },
    {
      id: "ask",
      label: "Ask",
      content: (
        <AskPanel
          matchId={matchId}
          session={session}
          overs={scorecard.innings.at(-1)?.overs ?? "0.0"}
        />
      ),
    },
    {
      id: "predict",
      label: "Predict",
      content: (
        <PredictPanel
          matchId={matchId}
          loop={newest?.loop}
          scorecard={scorecard}
          setup={setup}
          session={session}
          mine={mine}
        />
      ),
    },
    {
      id: "chat",
      label: "Chat",
      news: unread,
      content: (
        <ChatPanel
          matchId={matchId}
          messages={live.chat}
          session={session}
          onSent={live.addMessage}
        />
      ),
    },
    {
      id: "leaders",
      label: "Leaders",
      content: (
        <LeaderboardPanel
          rows={live.leaderboard}
          mine={mine.data?.standing ?? null}
          userId={session?.user.id}
          onPredict={() => selectTab("predict")}
        />
      ),
    },
    { id: "card", label: "Scorecard", content: <ScorecardTables scorecard={scorecard} /> },
  ];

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
          <Tabs label="Match" tabs={tabs} active={tab} onSelect={selectTab} />
        </div>
      )}
      <p className="sr-only" aria-live="polite">
        {newest && announcement(newest)}
      </p>
    </main>
  );
}
