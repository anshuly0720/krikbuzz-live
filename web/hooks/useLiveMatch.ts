"use client";

/** Loads a match and keeps it live. Everything the match screen shows comes from here. */
import { useEffect, useReducer, useState } from "react";

import { useSaving } from "@/hooks/useSaving";
import {
  ApiError,
  getBalls,
  getChat,
  getLeaderboard,
  getMatch,
  getSummaries,
  liveUrl,
} from "@/lib/api";
import { LiveConnection, type Socket, type Status } from "@/lib/connection";
import { EMPTY, reduce, type LiveState } from "@/lib/live";
import { savedMatch } from "@/lib/saved";
import type { Ball, ChatMessage } from "@/lib/types";

/** Balls we ask for again, because the AI may have written their lines while we were away. */
const BALLS_AGAIN = 6;
const TRY_AGAIN = 8000; // ms, while only the saved copy can be shown

export type LiveMatch = LiveState & {
  status: Status;
  loaded: boolean;
  error: string | null;
  reload: () => void;
  addMessage: (message: ChatMessage) => void; // our own, as soon as the server has it
};

export function useLiveMatch(matchId: string): LiveMatch {
  const [state, dispatch] = useReducer(reduce, EMPTY);
  const [status, setStatus] = useState<Status>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [round, startOver] = useReducer((n: number) => n + 1, 0);
  useSaving(matchId, state, status);

  useEffect(() => {
    let stopped = false;
    let ready = false;
    let lastSeq = 0;
    let knownLoop = 0; // the match whose teams and toss we know
    let restLoaded = false;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;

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

    /** What balls don't tell us. Needed at the start and after every time we were away. */
    function loadTheRest() {
      restLoaded = true;
      getChat(matchId).then(
        (messages) => !stopped && dispatch({ type: "chat", messages }),
        () => {},
      );
      getLeaderboard(matchId).then(
        (leaderboard) => !stopped && dispatch({ type: "leaderboard", leaderboard }),
        () => {},
      );
      getSummaries(matchId).then(
        (summaries) => !stopped && dispatch({ type: "summaries", summaries }),
        () => {},
      );
    }

    const connection = new LiveConnection({
      open: (since) => new WebSocket(liveUrl(matchId, since)) as unknown as Socket,
      lastSeq: () => lastSeq,
      onStatus: (next) => {
        // While normal requests work, "slow" stays true until the connection is really back
        setStatus((now) => (now === "slow" && next === "reconnecting" ? now : next));
        // Normally this waits for the connection. If that fails, chat and the rest come first.
        if (next === "reconnecting" && !restLoaded) loadTheRest();
      },
      onBalls: addBalls,
      onStillFailing: () => {
        // Some office and school networks block WebSockets. Normal requests still get through,
        // so those fans see every ball too, a few seconds later.
        getBalls(matchId, Math.max(0, lastSeq - BALLS_AGAIN)).then(
          (balls) => {
            if (stopped) return;
            addBalls(balls);
            loadTheRest();
            setStatus((now) => (now === "reconnecting" ? "slow" : now));
          },
          () => !stopped && setStatus((now) => (now === "slow" ? "reconnecting" : now)),
        );
      },
      onMessage: (message) => {
        if (message.type === "viewers") dispatch({ type: "viewers", count: message.count });
        if (message.type === "chat") dispatch({ type: "chat", messages: [message.message] });
        if (message.type === "leaderboard") dispatch(message);
        if (message.type === "commentary") dispatch({ type: "commentary", line: message });
        if (message.type === "innings_summary")
          dispatch({ type: "summaries", summaries: [message] });
        if (message.type === "hello") {
          if (restLoaded) {
            getBalls(matchId, Math.max(0, lastSeq - BALLS_AGAIN)).then(
              (balls) => !stopped && addBalls(balls),
              () => {},
            );
          }
          loadTheRest();
          dispatch({ type: "viewers", count: Math.max(1, message.viewers) });
          if (message.lastSeq < lastSeq) startOver(); // the server's data was reset: start over
        }
      },
    });

    // First normal requests: they are compressed, and their errors are easier to explain.
    // The summary is above the balls. If it came later, it would push them down.
    const summary = getSummaries(matchId).catch(() => []);
    Promise.all([getMatch(matchId), getBalls(matchId), summary]).then(
      ([match, balls, summaries]) => {
        if (stopped) return;
        ready = true;
        knownLoop = match.loop;
        setError(null);
        dispatch({ type: "loaded", match, balls });
        dispatch({ type: "summaries", summaries });
        track(balls);
        connection.connect();
      },
      (reason) => {
        if (stopped) return;
        const unreachable = reason instanceof ApiError && (!reason.status || reason.status >= 500);
        const saved = unreachable ? savedMatch(matchId) : null;
        if (saved) {
          dispatch({ type: "saved", state: saved });
          setStatus("offline");
          retryTimer = setTimeout(startOver, TRY_AGAIN);
          return;
        }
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
      clearTimeout(retryTimer);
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
  const addMessage = (message: ChatMessage) => dispatch({ type: "chat", messages: [message] });
  return { ...state, status, loaded: state.match !== null, error, reload, addMessage };
}
