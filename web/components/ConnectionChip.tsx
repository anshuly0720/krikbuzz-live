import type { Status } from "@/lib/connection";

type Props = { status: Status; lastBallAt: number | undefined };

/** "06:12", or "24 Dec, 06:12" for a copy from another day. */
function when(time: number): string {
  const date = new Date(time);
  const today = date.toDateString() === new Date().toDateString();
  const day = today ? {} : ({ day: "numeric", month: "short" } as const);
  return date.toLocaleString(undefined, { ...day, hour: "2-digit", minute: "2-digit" });
}

/** Says in words whether the numbers on the screen are up to date. */
export default function ConnectionChip({ status, lastBallAt }: Props) {
  const text = {
    connecting: "Connecting…",
    live: "Live",
    reconnecting: "Reconnecting…",
    slow: "Updating every few seconds",
    offline: lastBallAt ? `Offline, last ball ${when(lastBallAt)}` : "Offline",
  }[status];
  return (
    <span role="status" className="inline-flex shrink-0 items-center gap-1.5 text-sm font-semibold">
      <span
        aria-hidden="true"
        className={`size-2.5 rounded-full ${status === "live" ? "bg-[#5fe39b]" : "bg-six"}`}
      />
      {text}
    </span>
  );
}
