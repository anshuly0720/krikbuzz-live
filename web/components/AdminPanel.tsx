"use client";

/**
 * Controls for the demo match, and a look behind the scenes. Hiding this page from fans is only
 * a courtesy: the server checks the role on every request.
 */
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import BallChip from "@/components/BallChip";
import LoginPrompt from "@/components/LoginPrompt";
import { ScoreStrip } from "@/components/Scoreboard";
import { useLiveMatch } from "@/hooks/useLiveMatch";
import { ApiError, getOverview, getStatus, simulate, type Command } from "@/lib/api";
import { setupOf } from "@/lib/live";
import { buildScorecard } from "@/lib/scorecard";
import { saveSession, useSession } from "@/lib/session";
import type { AdminOverview, SystemStatus } from "@/lib/types";

const EVENTS = [
  ["wicket", "Wicket"],
  ["six", "Six"],
  ["four", "Four"],
  ["wide", "Wide"],
  ["noball", "No ball"],
] as const;

const SPEEDS = [1000, 1500, 2000, 2500];

const button =
  "min-h-12 rounded border border-muted px-4 font-semibold hover:border-link hover:text-link aria-disabled:opacity-60";

export default function AdminPanel({ matchId }: { matchId: string }) {
  const session = useSession();
  return (
    <main id="content" className="mx-auto max-w-5xl px-4 py-6">
      <h1 className="text-3xl font-bold tracking-tight">Admin</h1>
      <div className="mt-5">
        {!session ? (
          <LoginPrompt
            why="Log in as an admin to control the match."
            back="/admin/"
            signup={false}
          />
        ) : session.user.role !== "admin" ? (
          <p>You are logged in as {session.user.name}, and only admins can use this page.</p>
        ) : (
          <div className="grid gap-6 lg:grid-cols-2 lg:items-start">
            <Simulator matchId={matchId} token={session.token} />
            <System token={session.token} />
          </div>
        )}
      </div>
    </main>
  );
}

function Simulator({ matchId, token }: { matchId: string; token: string }) {
  const live = useLiveMatch(matchId);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ text: string; bad?: boolean }>({ text: "" });
  const [sure, setSure] = useState(false); // "New match" asks once more

  const newest = live.balls.at(-1);
  const { match, balls } = live;
  const scorecard = useMemo(() => {
    const setup = setupOf(match, balls.at(-1)?.loop);
    return buildScorecard(balls, setup ?? { battingFirst: "…", battingSecond: "…", overs: 20 });
  }, [match, balls]);

  async function send(command: Command, done: string) {
    if (busy) return; // not `disabled`: a button that is switched off loses the keyboard
    setBusy(true);
    setSure(false);
    try {
      await simulate(matchId, command, token);
      setNote({ text: done });
    } catch (reason) {
      if (!(reason instanceof ApiError)) throw reason;
      if (reason.status === 401) saveSession(null);
      setNote({ text: reason.message, bad: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="simulator" className="min-w-0 rounded-lg bg-panel p-4">
      <h2 id="simulator" className="text-xl font-bold">
        Simulator
      </h2>
      <div className="mt-3 rounded-lg bg-board pb-4 text-chalk">
        <ScoreStrip live={live} scorecard={scorecard} />
        <p className="flex min-h-8 items-center gap-2 px-4">
          {newest && (
            <>
              <BallChip ball={newest} />
              <span className="text-faded">
                {newest.bowler} to {newest.batter}
              </span>
            </>
          )}
        </p>
      </div>

      <Group label="Bowl now">
        {EVENTS.map(([event, label]) => (
          <button
            key={event}
            type="button"
            aria-disabled={busy}
            className={button}
            onClick={() =>
              send(
                { action: "event", event },
                event === "wicket"
                  ? "Wicket coming up. Each browser gets at most one alert a minute."
                  : `${label} coming up.`,
              )
            }
          >
            {label}
          </button>
        ))}
        <button
          type="button"
          aria-disabled={busy}
          className={button}
          onClick={() => send({ action: "next" }, "Ball coming up.")}
        >
          Any ball
        </button>
      </Group>

      <Group label="Time between balls">
        {SPEEDS.map((ms) => (
          <button
            key={ms}
            type="button"
            aria-disabled={busy}
            className={button}
            onClick={() =>
              send({ action: "speed", intervalMs: ms }, ms === 1000 ? "A ball every second now." : `A ball every ${ms / 1000} seconds now.`)
            }
          >
            {ms / 1000} s
          </button>
        ))}
      </Group>

      <Group label="Match">
        <button
          type="button"
          aria-disabled={busy}
          className={button}
          onClick={() => send({ action: "pause" }, "Paused. It goes on by itself after a minute.")}
        >
          Pause
        </button>
        <button
          type="button"
          aria-disabled={busy}
          className={button}
          onClick={() => send({ action: "resume" }, "Going on.")}
        >
          Resume
        </button>
        <button
          type="button"
          aria-disabled={busy}
          className={sure ? `${button} border-out text-error` : button}
          onClick={() =>
            sure ? send({ action: "reset" }, "A new match has started.") : setSure(true)
          }
        >
          {sure ? "End this match for everyone?" : "New match"}
        </button>
      </Group>

      <p
        role="status"
        className={`mt-4 min-h-6 font-semibold ${note.bad ? "text-error" : "text-muted"}`}
      >
        {note.text}
      </p>
    </section>
  );
}

function Group({ label, children }: { label: string; children: ReactNode }) {
  return (
    <fieldset className="mt-5">
      <legend className="font-semibold">{label}</legend>
      <div className="mt-2 flex flex-wrap gap-2">{children}</div>
    </fieldset>
  );
}

/** Asks again and again, and keeps the last answer when a request fails. */
function usePolling<T>(ask: () => Promise<T>, every: number): [T | null, string | null] {
  const [answer, setAnswer] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const latest = await ask();
        if (stopped) return;
        setAnswer(latest);
        setError(null);
      } catch (reason) {
        if (stopped) return;
        setError(reason instanceof ApiError ? reason.message : "Something went wrong.");
      }
      timer = setTimeout(refresh, every);
    }
    refresh();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [ask, every]);
  return [answer, error];
}

function System({ token }: { token: string }) {
  const [status, statusError] = usePolling<SystemStatus>(getStatus, 3000);
  const overview = useCallback(() => getOverview(token), [token]);
  const [numbers, numbersError] = usePolling<AdminOverview>(overview, 15_000);
  const age = status?.lastBallAgeMs ?? null;
  const viewers = Object.entries(status?.viewers ?? {}).sort();

  return (
    <section aria-labelledby="system" className="min-w-0 rounded-lg bg-panel p-4">
      <h2 id="system" className="text-xl font-bold">
        System
      </h2>
      {(statusError ?? numbersError) && (
        <p role="alert" className="mt-3 rounded bg-out-soft p-3 font-semibold">
          {statusError ?? numbersError}
        </p>
      )}
      <dl className="mt-3 divide-y divide-line">
        <Row name="Answered by">{status?.instance ?? "…"}</Row>
        <Row name="Last ball">{age === null ? "…" : `${(age / 1000).toFixed(1)} s ago`}</Row>
        <Row name="Postgres">{status ? (status.db ? "Working" : "Not answering") : "…"}</Row>
        <Row name="Redis">{status ? (status.redis ? "Working" : "Not answering") : "…"}</Row>
        {viewers.map(([instance, count]) => (
          <Row key={instance} name={`Live connections, ${instance}`}>
            {count}
          </Row>
        ))}
        <Row name="Browsers with wicket alerts">{numbers?.wicketAlerts ?? "…"}</Row>
      </dl>

      <h3 className="mt-6 font-bold">AI requests in the last 24 hours</h3>
      {numbers?.ai.length === 0 && <p className="mt-2 text-muted">None yet.</p>}
      {!!numbers?.ai.length && (
        <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="AI requests">
          <table className="mt-2 w-full whitespace-nowrap">
            <thead className="text-sm text-muted">
              <tr>
                <th scope="col" className="py-1 pr-3 text-left font-normal">
                  Job
                </th>
                <th scope="col" className="py-1 pr-3 text-left font-normal">
                  Model
                </th>
                <th scope="col" className="py-1 pr-3 text-right font-normal">
                  Sent
                </th>
                <th scope="col" className="py-1 pr-3 text-right font-normal">
                  Worked
                </th>
                <th scope="col" className="py-1 text-right font-normal">
                  Time
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line tabular-nums">
              {numbers.ai.map((row) => (
                <tr key={row.job + row.model}>
                  <td className="py-2 pr-3">{row.job}</td>
                  <td className="py-2 pr-3">{row.model.replace(/^.*\//, "")}</td>
                  <td className="py-2 pr-3 text-right">{row.requests}</td>
                  <td className="py-2 pr-3 text-right">{row.ok}</td>
                  <td className="py-2 text-right">{row.ok ? `${(row.ms / 1000).toFixed(1)} s` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Row({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-2">
      <dt className="text-muted">{name}</dt>
      <dd className="font-semibold tabular-nums">{children}</dd>
    </div>
  );
}
