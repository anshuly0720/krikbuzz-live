"use client";

import { useEffect } from "react";

/** Starts public/sw.js. Not while developing: it would keep serving old files. */
export default function ServiceWorker() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js").catch(() => {
      // Private windows in some browsers don't allow it. The site works without it, too.
    });
  }, []);
  return null;
}
