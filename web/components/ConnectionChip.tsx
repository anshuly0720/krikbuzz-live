import type { Status } from "@/lib/connection";

type Props = { status: Status; lastBallAt: number | undefined };

/** Says in words whether the numbers on the screen are up to date. */
export default function ConnectionChip({ status, lastBallAt }: Props) {
  const time = lastBallAt && new Date(lastBallAt).toLocaleTimeString();
  const text = {
    connecting: "Connecting…",
    live: "Live",
    reconnecting: "Reconnecting…",
    slow: "Updating every few seconds",
    offline: time ? `Offline since ${time}` : "Offline",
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
