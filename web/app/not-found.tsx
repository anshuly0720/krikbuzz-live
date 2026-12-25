import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Page not found" };

/** For every address that doesn't exist. The Caddyfile sends those requests here. */
export default function NotFound() {
  return (
    <main id="content" className="mx-auto max-w-2xl px-4 py-8 lg:py-14">
      <h1 className="text-balance text-3xl font-bold leading-tight tracking-tight sm:text-4xl">
        There is no page at this address
      </h1>
      <p className="mt-3 max-w-prose text-lg text-muted">
        Check it for a typing mistake, or go to the match.
      </p>
      <Link
        href="/match/demo/"
        className="mt-6 inline-flex min-h-12 items-center rounded bg-board px-5 font-bold text-chalk hover:brightness-125"
      >
        Watch live
      </Link>
    </main>
  );
}
