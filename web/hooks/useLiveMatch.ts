"use client";

/** Loads a match and keeps it live. Everything the match screen shows comes from here. */
import { useEffect, useReducer, useState } from "react";

import { ApiError, getBalls, getMatch, liveUrl } from "@/lib/api";
import { LiveConnection, type Socket, type Status } from "@/lib/connection";
import { EMPTY, reduce, type LiveState } from "@/lib/live";
import type { Ball } from "@/lib/types";

export type LiveMatch = LiveState & {
  status: Status;
  loaded: boolean;
  error: string | null;
  reload: () => void;
};

export function useLiveMatch(matchId: string): LiveMatch {
  const [state, dispatch] = useReducer(reduce, EMPTY);
  const [status, setStatus] = useState<Status>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [round, startOver] = useReducer((n: number) => n + 1, 0);

  useEffect(() => {
    let stopped = false;
    let ready = false;
    let lastSeq = 0;
    let knownLoop = 0; // the match whose teams and toss we know

    function track(balls: Ball[]) {
      const newest = balls.at(-1);
      if (!newest) return;
      lastSeq = Math.max(lastSeq, newest.seq);
      if (newest.loop === knownLoop) return;
      // A new match has started: ask who bats first. If this fails, the next ball asks again.
      getMatch(matchId).then(
        (match) => {
          if (stopped) return;
          knownLoop = match.loop;
          dispatch({ type: "match", match });
        },
        () => {},
      );
    }

    function addBalls(balls: Ball[]) {
      dispatch({ type: "balls", balls });
      track(balls);
    }

    const connection = new LiveConnection({
      open: (since) => new WebSocket(liveUrl(matchId, since)) as unknown as Socket,
      lastSeq: () => lastSeq,
      onStatus: (next) =>
        // While normal requests work, "slow" stays true until the connection is really back
        setStatus((now) => (now === "slow" && next === "reconnecting" ? now : next)),
      onBalls: addBalls,
      onStillFailing: () => {
        // Some office and school networks block WebSockets. Normal requests still get through,
        // so those fans see every ball too, a few seconds later.
        getBalls(matchId, lastSeq).then(
          (balls) => {
            if (stopped) return;
            addBalls(balls);
            setStatus((now) => (now === "reconnecting" ? "slow" : now));
          },
          () => !stopped && setStatus((now) => (now === "slow" ? "reconnecting" : now)),
        );
      },
      onMessage: (message) => {
        if (message.type === "viewers") dispatch({ type: "viewers", count: message.count });
        if (message.type === "hello") {
          dispatch({ type: "viewers", count: Math.max(1, message.viewers) });
          if (message.lastSeq < lastSeq) startOver(); // the server's data was reset: start over
        }
      },
    });

    // First a normal request: it is compressed, and its errors are easier to explain
    Promise.all([getMatch(matchId), getBalls(matchId)]).then(
      ([match, balls]) => {
        if (stopped) return;
        ready = true;
        knownLoop = match.loop;
        setError(null);
        dispatch({ type: "loaded", match, balls });
        track(balls);
        connection.connect();
      },
      (reason) => {
        if (stopped) return;
        setError(reason instanceof ApiError ? reason.message : "Something went wrong. Try again.");
      },
    );

    const wake = () => (ready ? connection.wake() : startOver());
    const sleep = () => ready && connection.goOffline();
    const visible = () => document.visibilityState === "visible" && ready && connection.wake();
    window.addEventListener("online", wake);
    window.addEventListener("offline", sleep);
    document.addEventListener("visibilitychange", visible);
    return () => {
      stopped = true;
      connection.stop();
      window.removeEventListener("online", wake);
      window.removeEventListener("offline", sleep);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [matchId, round]);

  function reload() {
    setError(null); // shows the loading screen again
    startOver();
  }
  return { ...state, status, loaded: state.match !== null, error, reload };
}
