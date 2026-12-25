import BallChip from "@/components/BallChip";
import ConnectionChip from "@/components/ConnectionChip";
import Plates from "@/components/Plates";
import type { LiveMatch } from "@/hooks/useLiveMatch";
import type { BatterLine, InningsCard, Scorecard } from "@/lib/scorecard";
import type { Ball } from "@/lib/types";

type Props = { live: LiveMatch; scorecard: Scorecard };

/** The part that stays at the top while a phone scrolls: who, how many, and is it live. */
export function ScoreStrip({ live, scorecard }: Props) {
  const card = scorecard.innings.at(-1)!;
  return (
    <section
      aria-label="Score"
      className="sticky top-0 z-10 h-[var(--strip)] bg-board px-4 pt-2 text-chalk lg:static lg:h-auto lg:rounded-t-lg lg:pb-3 lg:pt-4"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="truncate text-lg font-bold">{card.battingTeam}</h2>
        <ConnectionChip status={live.status} lastBallAt={live.balls.at(-1)?.ts} />
      </div>
      <div className="mt-1 flex items-end justify-between gap-3">
        <span className="text-[2.75rem] lg:text-[4rem]">
          <Plates value={`${card.runs}/${card.wickets}`} label={`${card.runs} for ${card.wickets}`} />
        </span>
        <span className="whitespace-nowrap pb-0.5 text-right leading-tight">
          <span className="font-board text-3xl font-bold tabular-nums">{card.overs}</span>
          <span className="text-faded lg:block"> of {card.maxBalls / 6} overs</span>
        </span>
      </div>
    </section>
  );
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

function situation(card: InningsCard, result: string | null): string {
  if (result) return `${result}.`;
  const scoring = card.legalBalls > 0 ? `Scoring ${card.runRate.toFixed(2)} an over.` : "";
  if (card.target === null) return scoring || "The match is just starting.";

  const need = `Need ${plural(card.runsNeeded!, "run")} from ${plural(card.ballsLeft, "ball")}`;
  const rate = card.requiredRunRate === null ? "" : `, ${card.requiredRunRate.toFixed(2)} an over`;
  return `${need}${rate}. ${scoring}`;
}

function BatterRow({ line, onStrike }: { line: BatterLine | undefined; onStrike: boolean }) {
  if (!line)
    return (
      <tr>
        <th scope="row" className="py-1 text-left font-normal text-faded">
          New batter coming in
        </th>
        <td colSpan={2} />
      </tr>
    );
  return (
    <tr>
      <th scope="row" className="py-1 text-left font-semibold">
        {line.name}
        {onStrike && (
          <span className="text-six">
            <span aria-hidden="true">*</span>
            <span className="sr-only"> (on strike)</span>
          </span>
        )}
      </th>
      <td className="text-right font-board text-2xl font-bold tabular-nums">{line.runs}</td>
      <td className="text-right font-board text-xl tabular-nums text-faded">{line.balls}</td>
    </tr>
  );
}

/** Balls of the over being bowled, or of the last one until the next over starts. */
function currentOver(balls: Ball[], innings: number): Ball[] {
  const last = balls.at(-1);
  if (!last || last.innings !== innings) return [];
  return balls.filter((b) => b.innings === innings && b.over === last.over);
}

/** Below the strip: the situation, the players in the middle, and this over. */
export function BoardDetails({ live, scorecard }: Props) {
  const card = scorecard.innings.at(-1)!;
  const batter = (name: string | null) => card.batters.find((b) => b.name === name);
  const bowler = card.bowlers.find((b) => b.name === card.bowler);
  const over = currentOver(live.balls, card.innings);
  const started = card.batters.length > 0;

  return (
    <section
      aria-label="In the middle"
      className="space-y-4 bg-board px-4 pb-5 text-chalk lg:rounded-b-lg"
    >
      <p className="text-lg">{situation(card, scorecard.result)}</p>

      {started && (
        <table className="w-full border-t border-white/15">
          <caption className="sr-only">Batters at the crease</caption>
          <thead className="text-sm text-faded">
            <tr>
              <th scope="col" className="pt-2 text-left font-normal">
                Batting
              </th>
              <th scope="col" className="w-14 pt-2 text-right font-normal">
                Runs
              </th>
              <th scope="col" className="w-14 pt-2 text-right font-normal">
                Balls
              </th>
            </tr>
          </thead>
          <tbody>
            <BatterRow line={batter(card.striker)} onStrike />
            <BatterRow line={batter(card.nonStriker)} onStrike={false} />
          </tbody>
        </table>
      )}

      {bowler && (
        <table className="w-full border-t border-white/15">
          <caption className="sr-only">Bowler</caption>
          <thead className="text-sm text-faded">
            <tr>
              <th scope="col" className="pt-2 text-left font-normal">
                Bowling
              </th>
              <th scope="col" className="w-14 pt-2 text-right font-normal">
                Overs
              </th>
              <th scope="col" className="w-14 pt-2 text-right font-normal">
                Runs
              </th>
              <th scope="col" className="w-16 pt-2 text-right font-normal">
                Wickets
              </th>
            </tr>
          </thead>
          <tbody>
            <tr className="font-board text-2xl font-bold tabular-nums">
              <th scope="row" className="py-1 text-left font-sans text-base font-semibold">
                {bowler.name}
              </th>
              <td className="text-right text-xl font-normal text-faded">{bowler.overs}</td>
              <td className="text-right">{bowler.runs}</td>
              <td className="text-right">{bowler.wickets}</td>
            </tr>
          </tbody>
        </table>
      )}

      {over.length > 0 && (
        <div className="border-t border-white/15 pt-3">
          <h3 className="text-sm text-faded">
            Over {over[0].over + 1}: {plural(over.reduce((sum, b) => sum + b.runs, 0), "run")}
          </h3>
          <ol className="mt-2 flex min-h-8 flex-wrap gap-2">
            {over.map((ball) => (
              <li key={ball.seq}>
                <BallChip ball={ball} />
              </li>
            ))}
          </ol>
        </div>
      )}

      <p className="min-h-[2.0625rem] border-t border-white/15 pt-3 text-sm text-faded">
        {live.viewers !== null && `${live.viewers === 1 ? "1 person" : `${live.viewers} people`} watching. `}
        {live.lastResult && `Last match: ${live.lastResult}.`}
      </p>
    </section>
  );
}
