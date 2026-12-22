import type { Metadata } from "next";

import MatchCentre from "@/components/MatchCentre";

export const metadata: Metadata = { title: "Live match" };

// Static export pre-renders only the ids returned below; any other id is a 404.
export const dynamicParams = false;

export function generateStaticParams() {
  return [{ id: "demo" }];
}

export default async function MatchPage({ params }: PageProps<"/match/[id]">) {
  const { id } = await params;
  return <MatchCentre matchId={id} />;
}
