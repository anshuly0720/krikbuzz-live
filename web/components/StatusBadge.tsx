"use client";

import { useEffect, useState } from "react";

import { getHealth, type Health } from "@/lib/api";

type State = { kind: "loading" } | { kind: "ok"; health: Health } | { kind: "error" };

/** Calls /api/health once and shows whether the API is reachable and which instance answered. */
export default function StatusBadge() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    getHealth()
      .then((health) => setState(health.ok ? { kind: "ok", health } : { kind: "error" }))
      .catch(() => setState({ kind: "error" }));
  }, []);

  const label =
    state.kind === "loading"
      ? "Checking API…"
      : state.kind === "ok"
        ? `API online${state.health.instance ? ` · ${state.health.instance}` : ""}`
        : "API offline";

  const color =
    state.kind === "ok"
      ? "bg-green-100 text-green-800"
      : state.kind === "error"
        ? "bg-red-100 text-red-800"
        : "bg-gray-100 text-gray-700";

  return (
    <span
      role="status"
      aria-live="polite"
      className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-medium ${color}`}
    >
      <span aria-hidden="true" className="h-2 w-2 rounded-full bg-current" />
      {label}
    </span>
  );
}