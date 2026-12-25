"use client";

/**
 * Who is logged in. The token is kept in localStorage, so it survives a reload, and is sent
 * as a Bearer token (the API contract asks for that). ARCHITECTURE.md explains the trade-off.
 */
import { useSyncExternalStore } from "react";

import type { Session } from "@/lib/api";

const KEY = "krikbuzz.session";
const listeners = new Set<() => void>();
let cache: { raw: string | null; session: Session | null } = { raw: null, session: null };

/** Anything that isn't a complete login counts as logged out, or every page would crash. */
export function parseSession(raw: string | null): Session | null {
  const value = JSON.parse(raw ?? "null");
  const user = value?.user;
  const complete =
    typeof value?.token === "string" &&
    typeof user?.id === "number" &&
    typeof user.name === "string" &&
    typeof user.role === "string";
  return complete ? value : null;
}

function read(): Session | null {
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(KEY);
    // React compares by reference, so parse again only when the text has changed
    if (raw !== cache.raw) cache = { raw, session: parseSession(raw) };
  } catch {
    cache = { raw, session: null }; // storage is blocked or damaged: simply not logged in
  }
  return cache.session;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener("storage", listener); // logged in or out in another tab
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

export function saveSession(session: Session | null): void {
  try {
    if (session) localStorage.setItem(KEY, JSON.stringify(session));
    else localStorage.removeItem(KEY);
  } catch {
    // Private mode without storage: the login can't be kept
  }
  listeners.forEach((listener) => listener());
}

/** Null when logged out, and while the page is being pre-rendered. */
export function useSession(): Session | null {
  return useSyncExternalStore(subscribe, read, () => null);
}
