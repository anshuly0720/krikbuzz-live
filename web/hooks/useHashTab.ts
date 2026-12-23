"use client";

/** The open tab, kept in the address (/match/demo/#chat): it survives a reload and a login. */
import { useSyncExternalStore } from "react";

let current = "";

function read(): string {
  const hash = window.location.hash.slice(1);
  if (hash && hash !== "content") current = hash; // "content" is the skip link, not a tab
  return current;
}

function subscribe(listener: () => void): () => void {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

export function useHashTab(ids: string[]): [string, (id: string) => void] {
  const wanted = useSyncExternalStore(subscribe, read, () => "");
  function select(id: string) {
    window.history.replaceState(null, "", `#${id}`); // no new entry for the back button
    window.dispatchEvent(new Event("hashchange"));
  }
  return [ids.includes(wanted) ? wanted : ids[0], select];
}
