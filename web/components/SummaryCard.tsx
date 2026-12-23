import type { InningsSummary } from "@/lib/types";

type Props = { summaries: InningsSummary[]; loop: number | undefined; innings: number };

/** The innings that ended last: the first one of this match, or the end of the match before. */
export default function SummaryCard({ summaries, loop, innings }: Props) {
  const newest = summaries[0];
  if (!newest || loop === undefined) return null;
  const thisMatch = newest.loop === loop;
  if (!thisMatch && !(newest.loop === loop - 1 && innings === 1)) return null;

  const title = thisMatch
    ? newest.innings === 1
      ? "The first innings"
      : "The end of the match"
    : "The match before";
  return (
    <details open className="border-b border-line px-4 py-3">
      <summary className="min-h-8 cursor-pointer font-semibold text-link">{title}</summary>
      <p className="mt-1 text-xl font-bold leading-snug">{newest.headline}</p>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        {newest.highlights.map((highlight) => (
          <li key={highlight}>{highlight}</li>
        ))}
      </ul>
      <p className="mt-2 text-sm text-muted">
        {newest.source === "ai"
          ? "Written by AI, every number checked against the scorecard."
          : "Taken from the scorecard."}
      </p>
    </details>
  );
}
