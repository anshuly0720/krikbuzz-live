"use client";

/** The logged-in fan's own guesses in this match, and their place on the leaderboard. */
import { useEffect, useReducer, useState } from "react";

import { ApiError, getMyPredictions, type MyPredictions, type Session } from "@/lib/api";
import { saveSession } from "@/lib/session";
import type { Prediction } from "@/lib/types";

export type PredictionsState = {
  data: MyPredictions | null; // null while loading
  failed: boolean;
  add: (prediction: Prediction) => void;
  refresh: () => void;
};

/** Loads again whenever `moment` changes, which is after every over. */
export function usePredictions(
  matchId: string,
  session: Session | null,
  moment: string,
): PredictionsState {
  const [loaded, setLoaded] = useState<{ token: string; data: MyPredictions } | null>(null);
  const [failed, setFailed] = useState(false);
  const [round, refresh] = useReducer((n: number) => n + 1, 0);
  const token = session?.token;

  useEffect(() => {
    if (!token) return;
    let stopped = false;
    // The points are given right after the over's last ball, so wait a moment. The random part
    // spreads the requests of all fans.
    const timer = setTimeout(
      () => {
        getMyPredictions(matchId, token).then(
          (data) => {
            if (stopped) return;
            setLoaded({ token, data });
            setFailed(false);
          },
          (reason) => {
            if (stopped) return;
            if (reason instanceof ApiError && reason.status === 401) saveSession(null);
            else setFailed(true);
          },
        );
      },
      400 + Math.random() * 600,
    );
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [matchId, token, moment, round]);

  const data = loaded && loaded.token === token ? loaded.data : null; // not someone else's
  return {
    data,
    failed,
    refresh,
    add: (prediction) =>
      token &&
      setLoaded((now) => ({
        token,
        data: {
          standing: now?.token === token ? now.data.standing : null,
          predictions: [prediction, ...(now?.token === token ? now.data.predictions : [])],
        },
      })),
  };
}
