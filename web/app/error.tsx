"use client";

/** Shown instead of a page that crashed. The header above it still works. */
export default function ErrorPage() {
  return (
    <main id="content" className="mx-auto max-w-2xl px-4 py-8 lg:py-14">
      <h1 className="text-balance text-3xl font-bold leading-tight tracking-tight sm:text-4xl">
        This page stopped working
      </h1>
      <p className="mt-3 max-w-prose text-lg text-muted">
        The mistake is on our side. Load the page again to go on.
      </p>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="mt-6 min-h-12 rounded bg-board px-5 font-bold text-chalk hover:brightness-125"
      >
        Load again
      </button>
    </main>
  );
}
