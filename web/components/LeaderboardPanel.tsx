import type { LeaderRow } from "@/lib/types";

type Props = {
  rows: LeaderRow[] | null;
  mine: LeaderRow | null; // the logged-in fan's own row, wherever they stand
  userId: number | undefined;
  onPredict: () => void;
};

const SHOWN = 10; // as many as the update after every over brings

const number = "w-[4.25rem] py-2.5 text-right tabular-nums";

function Row({ row, isMe }: { row: LeaderRow; isMe: boolean }) {
  return (
    <tr className={isMe ? "bg-page font-bold" : ""}>
      <td className="w-16 py-2.5 pl-4 font-board text-2xl font-bold leading-none tabular-nums">
        {row.rank}
      </td>
      <th scope="row" className="max-w-0 truncate py-2.5 text-left font-semibold">
        {row.name}
        {isMe && " (you)"}
      </th>
      <td className={number}>{row.points}</td>
      <td className={number}>{row.exact}</td>
      <td className={`${number} w-[5.25rem] pr-4`}>{row.predictions}</td>
    </tr>
  );
}

/** The best fans of all matches, plus your own place if you are further down. */
export default function LeaderboardPanel({ rows: all, mine, userId, onPredict }: Props) {
  if (!all) {
    return (
      <div className="space-y-3 p-4" aria-busy="true">
        <p className="sr-only" role="status">
          Loading the leaderboard
        </p>
        {[0, 1, 2, 3, 4].map((i) => (
          <div key={i} className="bone h-9 w-full" />
        ))}
      </div>
    );
  }
  if (all.length === 0) {
    return (
      <div className="p-4">
        <h2 className="text-xl font-bold">Nobody has points yet</h2>
        <p className="text-muted">Guess the runs in the next over and take first place.</p>
        <button
          type="button"
          onClick={onPredict}
          className="mt-3 min-h-12 rounded bg-board px-5 font-bold text-chalk hover:brightness-125"
        >
          Guess the next over
        </button>
      </div>
    );
  }
  const rows = all.slice(0, SHOWN);
  const listed = rows.some((row) => row.userId === userId);
  return (
    <div className="pb-4">
      <p className="px-4 pt-4 text-muted">
        The top {SHOWN} from all matches, updated after every over. You get 10 points for the right
        range and 3 for the one next to it.
      </p>
      <table className="mt-2 w-full">
        <caption className="sr-only">Leaderboard</caption>
        <thead className="border-b border-line text-sm text-muted">
          <tr>
            <th scope="col" className="pl-4 text-left font-normal">
              Place
            </th>
            <th scope="col" className="text-left font-normal">
              Fan
            </th>
            <th scope="col" className={`${number} font-normal`}>
              Points
            </th>
            <th scope="col" className={`${number} font-normal`}>
              Exact
            </th>
            <th scope="col" className={`${number} w-[5.25rem] pr-4 font-normal`}>
              Guesses
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row) => (
            <Row key={row.userId} row={row} isMe={row.userId === userId} />
          ))}
        </tbody>
        {mine && !listed && (
          <tbody className="border-t-4 border-line">
            <Row row={mine} isMe />
          </tbody>
        )}
      </table>
    </div>
  );
}
