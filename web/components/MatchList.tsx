"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import Plates from "@/components/Plates";
import { ApiError, getMatches } from "@/lib/api";
import type { MatchSummary } from "@/lib/types";

const REFRESH = 5000;

function battingTeam(match: MatchSummary): string {
  const first = match.battingFirst ?? match.teamA;
  const second = first === match.teamA ? match.teamB : match.teamA;
  return match.innings === 2 ? second : first;
}

/** The matches being played now, each as a small scoreboard that leads to the live page. */
export default function MatchList() {
  const [matches, setMatches] = useState<MatchSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const latest = await getMatches();
        if (stopped) return;
        setMatches(latest);
        setError(null);
      } catch (reason) {
        if (stopped) return;
        setError(reason instanceof ApiError ? reason.message : "Something went wrong.");
      }
      timer = setTimeout(refresh, REFRESH);
    }
    refresh();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);

  if (!matches) {
    return error ? (
      <p role="alert" className="mt-8 rounded-lg bg-out-soft p-5">
        {error} Trying again every few seconds.
      </p>
    ) : (
      <div aria-busy="true" className="mt-8 h-52 rounded-lg bg-board p-5 text-chalk">
        <p className="sr-only" role="status">
          Loading matches
        </p>
        <div className="bone h-6 w-56" />
        <div className="bone mt-4 h-14 w-44" />
      </div>
    );
  }

  if (matches.length === 0)
    return <p className="mt-8 text-muted">No match yet. The first one starts in a few seconds.</p>;

  return (
    <ul className="mt-8 space-y-4">
      {matches.map((match) => (
        <li key={match.id} className="rounded-lg bg-board p-5 text-chalk">
          <h2 className="text-lg font-bold">{match.title}</h2>
          {match.score && (
            <div className="mt-3 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
              <span className="text-6xl">
                <Plates
                  value={`${match.score.runs}/${match.score.wickets}`}
                  label={`${battingTeam(match)}, ${match.score.runs} for ${match.score.wickets}`}
                />
              </span>
              <p className="text-faded">
                {battingTeam(match)}, {match.score.overs} overs
                {match.score.target !== null && (
                  <span className="block">Chasing {match.score.target}</span>
                )}
              </p>
            </div>
          )}
          <Link
            href={`/match/${match.id}/`}
            className="mt-5 inline-flex min-h-12 items-center rounded bg-chalk px-5 font-bold text-board hover:bg-white"
          >
            Watch live
          </Link>
        </li>
      ))}
    </ul>
  );
}
