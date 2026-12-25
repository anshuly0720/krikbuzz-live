"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

import { alertsUntil, support, turnOff, turnOn } from "@/lib/alerts";
import type { Session } from "@/lib/api";

const never = () => () => {};

/** One row above the balls: get told about wickets, even with this page closed. */
export default function WicketAlerts({ matchId, session }: { matchId: string; session: Session | null }) {
  const possible = useSyncExternalStore(never, support, () => "no");
  const [until, setUntil] = useState(alertsUntil);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!until) return;
    const timer = setTimeout(() => setUntil(0), until - Date.now());
    return () => clearTimeout(timer);
  }, [until]);

  if (possible === "no") return null;

  async function toggle() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      if (until) await turnOff();
      setUntil(until ? 0 : await turnOn(matchId, session?.token));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const ends = new Date(until).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  return (
    <div className="border-b border-line px-4 py-3">
      <div className="flex items-center justify-between gap-4">
        <div>
          <p id="alerts" className="font-semibold">
            Wicket alerts
          </p>
          <p id="alerts-note" className="text-sm text-muted">
            {possible === "home-screen"
              ? "On an iPhone, first add this site to your Home Screen: tap Share, then Add to Home Screen."
              : until
                ? `On until ${ends}, even with this page closed. At most one a minute.`
                : "Get told when a wicket falls, for the next hour. At most one a minute."}
          </p>
        </div>
        {possible === "yes" && (
          <button
            type="button"
            role="switch"
            aria-checked={until > 0}
            aria-labelledby="alerts"
            aria-describedby="alerts-note"
            aria-disabled={busy}
            onClick={toggle}
            className={`flex h-12 w-20 shrink-0 items-center rounded-full border-2 px-1 transition-colors aria-disabled:opacity-60 ${
              until ? "justify-end border-link bg-link" : "justify-start border-muted"
            }`}
          >
            <span
              aria-hidden="true"
              className={`size-8 rounded-full ${until ? "bg-panel" : "bg-muted"}`}
            />
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="mt-2 rounded bg-out-soft p-3 font-semibold">
          {error}
        </p>
      )}
    </div>
  );
}
