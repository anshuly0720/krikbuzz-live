"use client";

import { useEffect, useState } from "react";

import LoginPrompt from "@/components/LoginPrompt";
import type { PredictionsState } from "@/hooks/usePredictions";
import { ApiError, predict, type Session } from "@/lib/api";
import {
  ballsUntilNextOver,
  BUCKETS,
  bucketLabel,
  nextOpenOver,
  overProgress,
} from "@/lib/predictions";
import type { Scorecard, Setup } from "@/lib/scorecard";
import { saveSession } from "@/lib/session";
import type { Bucket, OverRef, Prediction } from "@/lib/types";

type Props = {
  matchId: string;
  loop: number | undefined; // which match is being played
  scorecard: Scorecard;
  setup: Setup | null;
  session: Session | null;
  mine: PredictionsState;
};

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const sameOver = (a: OverRef, b: OverRef) => a.innings === b.innings && a.over === b.over;

type Problem = { over: OverRef; text: string };

type GuessProps = {
  matchId: string;
  session: Session;
  over: OverRef;
  name: string;
  guess: Bucket | undefined;
  mine: PredictionsState;
  onProblem: (problem: Problem | null) => void;
};

/** The three buttons for one over. One tap is the guess: there are only seconds to decide. */
function Guess({ matchId, session, over, name, guess, mine, onProblem }: GuessProps) {
  const [sending, setSending] = useState<Bucket | null>(null);

  // The buttons change to the next over when an over starts. A tap that was meant for the old
  // one must not count for the new one, so new buttons wait a moment.
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setReady(true), 800);
    return () => clearTimeout(timer);
  }, []);

  async function choose(bucket: Bucket) {
    setSending(bucket);
    // The buttons are switched off now, so the keyboard needs another place to go on from
    document.getElementById("predict-next")?.focus({ preventScroll: true });
    onProblem(null);
    try {
      mine.add(await predict(matchId, session.token, over, bucket));
    } catch (reason) {
      if (!(reason instanceof ApiError)) throw reason;
      if (reason.status === 401) return saveSession(null);
      if (reason.code === "duplicate") mine.refresh(); // guessed on another device
      const late = reason.code === "over_locked";
      onProblem({ over, text: late ? `Too late, ${name} has started.` : reason.message });
    } finally {
      setSending(null);
    }
  }

  const chosen = guess ?? sending;
  return (
    <>
      <div className="mt-3 grid grid-cols-3 gap-2" role="group" aria-label={`Runs in ${name}`}>
        {BUCKETS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            aria-pressed={chosen === id}
            disabled={!!chosen || !mine.data || !ready}
            onClick={() => choose(id)}
            className={`min-h-20 rounded-lg border-2 px-1 font-board text-3xl font-bold leading-none ${
              chosen === id
                ? "border-board bg-board text-chalk"
                : "border-muted enabled:hover:bg-page disabled:border-line disabled:text-muted"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <p className="mt-2 min-h-6" role="status">
        {guess && `Your guess for ${name}: ${bucketLabel(guess)}.`}
      </p>
    </>
  );
}

function outcomeText({ status, points }: Prediction): string {
  if (status === "pending") return "…";
  return status === "void" ? "Not bowled" : `+${points}`;
}

export default function PredictPanel({ matchId, loop, scorecard, setup, session, mine }: Props) {
  const [problem, setProblem] = useState<Problem | null>(null);
  const card = scorecard.innings.at(-1)!;
  const open = nextOpenOver(scorecard);
  const guesses = (mine.data?.predictions ?? [])
    .filter((p) => p.loop === loop)
    .sort((a, b) => b.innings - a.innings || b.over - a.over);
  const guessFor = (over: OverRef) => guesses.find((p) => sameOver(p, over));

  /** "over 9", and whose, when it isn't in the innings being played */
  function overName({ innings, over }: OverRef, always = false): string {
    const team = setup && (innings === 1 ? setup.battingFirst : setup.battingSecond);
    return `over ${over + 1}${team && (always || innings !== card.innings) ? ` of ${team}` : ""}`;
  }

  function isBeingBowled(over: OverRef): boolean {
    const progress = overProgress(scorecard, over);
    return !!progress && !progress.finished;
  }

  const left = ballsUntilNextOver(card);
  const current = guesses.find(isBeingBowled);
  const latest = guesses.find((p) => p.status === "scored");

  return (
    <div className="space-y-7 p-4">
      <section aria-labelledby="predict-next">
        {open ? (
          <>
            <h2 id="predict-next" tabIndex={-1} className="text-xl font-bold">
              How many runs in {overName(open)}?
            </h2>
            <p className="text-muted">
              {left === 0 ? "Closes with the next ball." : `Closes in ${plural(left, "ball")}.`} You
              get one guess and can&apos;t change it.
            </p>
            {session ? (
              <Guess
                key={`${loop}.${open.innings}.${open.over}`}
                matchId={matchId}
                session={session}
                over={open}
                name={overName(open)}
                guess={guessFor(open)?.bucket}
                mine={mine}
                onProblem={setProblem}
              />
            ) : (
              <div className="mt-3">
                <LoginPrompt
                  why="Log in to guess. You get 10 points for the right range and 3 for the one next to it."
                  back={`/match/${matchId}/#predict`}
                />
              </div>
            )}
          </>
        ) : (
          <>
            <h2 id="predict-next" tabIndex={-1} className="text-xl font-bold">
              No over left to guess
            </h2>
            <p className="text-muted">
              This is the last over. The next match starts right after it, and you can guess again.
            </p>
          </>
        )}
        {/* Outside the buttons, which change to the next over the moment this one starts */}
        {problem && ((open && sameOver(problem.over, open)) || isBeingBowled(problem.over)) && (
          <p role="alert" className="mt-2 rounded bg-out-soft p-3 font-semibold">
            {problem.text}
          </p>
        )}
      </section>

      {session && (
        <>
          {(current || latest) && (
            <section aria-label="Your latest guesses" className="space-y-2">
              {current && (
                <p className="rounded-lg bg-page p-3">
                  <b>{overName(current).replace("over", "Over")}, being bowled now:</b>{" "}
                  {plural(overProgress(scorecard, current)!.runs, "run")} so far. You guessed{" "}
                  {bucketLabel(current.bucket)}.
                </p>
              )}
              {latest && (
                <p className="rounded-lg bg-page p-3" role="status">
                  <b>
                    {overName(latest).replace("over", "Over")}: {latest.points} points.
                  </b>{" "}
                  It had {plural(overProgress(scorecard, latest)?.runs ?? 0, "run")}, you guessed{" "}
                  {bucketLabel(latest.bucket)}.
                </p>
              )}
            </section>
          )}

          <section aria-labelledby="my-guesses">
            <h2 id="my-guesses" className="text-xl font-bold">
              Your guesses in this match
            </h2>
            {mine.data?.standing && (
              <p className="text-muted">
                {plural(mine.data.standing.points, "point")} from all matches, place{" "}
                {mine.data.standing.rank} on the leaderboard.
              </p>
            )}
            {!mine.data ? (
              mine.failed ? (
                <p role="alert" className="mt-2">
                  Your guesses didn&apos;t load.{" "}
                  <button
                    type="button"
                    onClick={mine.refresh}
                    className="min-h-11 font-semibold text-link underline"
                  >
                    Try again
                  </button>
                </p>
              ) : (
                <div className="bone mt-2 h-16 w-full" aria-busy="true" />
              )
            ) : guesses.length === 0 ? (
              <p className="mt-2 text-muted">None yet. Pick a range above before the over starts.</p>
            ) : (
              <table className="mt-2 w-full">
                <caption className="sr-only">Your guesses, the latest over first</caption>
                <thead className="border-b border-line text-left text-sm text-muted">
                  <tr>
                    <th scope="col" className="py-1 font-normal">
                      Over
                    </th>
                    <th scope="col" className="font-normal">
                      Guess
                    </th>
                    <th scope="col" className="text-right font-normal">
                      Runs
                    </th>
                    <th scope="col" className="text-right font-normal">
                      Points
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {guesses.map((p) => (
                    <tr key={p.id}>
                      <th scope="row" className="py-2 pr-2 text-left font-normal">
                        {overName(p, true).replace("over ", "")}
                      </th>
                      <td>{bucketLabel(p.bucket)}</td>
                      <td className="text-right tabular-nums">
                        {overProgress(scorecard, p)?.runs ?? "–"}
                      </td>
                      <td className="text-right font-bold tabular-nums">{outcomeText(p)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </div>
  );
}
