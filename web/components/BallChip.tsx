import { notation, outcome } from "@/lib/describe";
import type { Ball } from "@/lib/types";

/** One ball in a scorer's notation. Wickets, fours and sixes stand out by colour and by text. */
export default function BallChip({ ball }: { ball: Ball }) {
  const color = ball.wicket
    ? "bg-out text-white"
    : ball.batRuns === 6
      ? "bg-six text-[#14231c]"
      : ball.batRuns === 4
        ? "bg-four text-white"
        : "border border-current/40";
  return (
    <span
      className={`inline-flex h-8 min-w-8 items-center justify-center rounded-full px-1.5 font-board text-xl font-bold leading-none ${color}`}
    >
      <span aria-hidden="true">{notation(ball)}</span>
      <span className="sr-only">{outcome(ball)}</span>
    </span>
  );
}
