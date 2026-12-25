/** The last scorecard this browser has seen, for reading it without a connection. */
import type { LiveState } from "@/lib/live";

// Change the number whenever LiveState changes, so an old copy is never read by new code
const key = (matchId: string) => `krikbuzz.match.1.${matchId}`;

export function saveMatch(matchId: string, state: LiveState): void {
  if (!state.match || state.balls.length === 0) return;
  try {
    localStorage.setItem(key(matchId), JSON.stringify(state)); // at most about 130 KB
  } catch {
    // Storage is blocked or full: then there is just no copy
  }
}

export function savedMatch(matchId: string): LiveState | null {
  try {
    return JSON.parse(localStorage.getItem(key(matchId)) ?? "null");
  } catch {
    return null;
  }
}
