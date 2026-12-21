import Link from "next/link";

// Static export pre-renders only the ids returned below; any other id is a 404.
export const dynamicParams = false;

export function generateStaticParams() {
  return [{ id: "demo" }];
}

export default async function MatchPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <main className="mx-auto max-w-2xl p-6">
      <Link href="/" className="text-sm text-blue-600 hover:underline">
        ← Home
      </Link>
      <h1 className="mt-4 text-3xl font-bold">Match: {id}</h1>
      <p className="mt-2 text-gray-600">The live scoreboard arrives on Day 2.</p>
    </main>
  );
}