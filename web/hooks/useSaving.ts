"use client";

import { useEffect, useRef } from "react";

import type { Status } from "@/lib/connection";
import type { LiveState } from "@/lib/live";
import { saveMatch } from "@/lib/saved";

const EVERY = 10_000;

/** Saves the match every few seconds, when the connection changes and when the page is left. */
export function useSaving(matchId: string, state: LiveState, status: Status): void {
  const latest = useRef(state);
  useEffect(() => {
    latest.current = state;
  }, [state]);

  useEffect(() => {
    const save = () => saveMatch(matchId, latest.current);
    save();
    const timer = setInterval(save, EVERY);
    document.addEventListener("visibilitychange", save);
    window.addEventListener("pagehide", save);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", save);
      window.removeEventListener("pagehide", save);
    };
  }, [matchId, status]);
}
