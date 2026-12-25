"use client";

import Link from "next/link";

import { saveSession, useSession } from "@/lib/session";

const item = "inline-flex min-h-11 items-center rounded px-3 font-semibold hover:bg-white/10";

/** At the top of every page: the way home, and who is logged in. */
export default function SiteHeader() {
  const session = useSession();
  return (
    <header className="bg-board text-chalk">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-1 lg:px-3">
        <Link href="/" className={`${item} text-lg`}>
          Krikbuzz Live
        </Link>
        <nav aria-label="Account" className="flex min-w-0 items-center">
          {session ? (
            <>
              {session.user.role === "admin" ? (
                <Link href="/admin/" className={item}>
                  Admin
                </Link>
              ) : (
                <span className="truncate px-2 text-faded">{session.user.name}</span>
              )}
              <button type="button" onClick={() => saveSession(null)} className={item}>
                Log out
              </button>
            </>
          ) : (
            <>
              <Link href="/login/" className={item}>
                Log in
              </Link>
              <Link href="/signup/" className={item}>
                Sign up
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
