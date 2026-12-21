import Link from "next/link";

import StatusBadge from "@/components/StatusBadge";

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col items-start justify-center gap-6 p-6">
      <h1 className="text-4xl font-bold tracking-tight">Krikbuzz Live</h1>
      <p className="text-lg text-gray-600">
        Live scores, ball-by-ball commentary, predictions and fan chat for a match that never stops.
      </p>
      <StatusBadge />
      <Link
        href="/match/demo/"
        className="rounded-lg bg-blue-600 px-5 py-3 font-semibold text-white hover:bg-blue-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
      >
        Open the live match →
      </Link>
    </main>
  );
}