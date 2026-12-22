import type { InningsCard, Scorecard } from "@/lib/scorecard";

const number = "w-11 py-2 text-right tabular-nums";

function Innings({ card }: { card: InningsCard }) {
  const { extras } = card;
  const parts = [
    [extras.wide, "wides"],
    [extras.noball, "no-balls"],
    [extras.bye, "byes"],
    [extras.legbye, "leg byes"],
  ].filter(([count]) => count);

  return (
    <section aria-labelledby={`innings-${card.innings}`} className="px-4 pb-6 pt-4">
      <h3 id={`innings-${card.innings}`} className="flex justify-between text-lg font-bold">
        <span>{card.battingTeam}</span>
        <span className="tabular-nums">
          {card.runs}/{card.wickets} <span className="font-normal text-muted">({card.overs})</span>
        </span>
      </h3>

      {card.batters.length === 0 ? (
        <p className="py-2 text-muted">Yet to bat.</p>
      ) : (
        <>
          <table className="mt-2 w-full">
            <caption className="sr-only">Batting, {card.battingTeam}</caption>
            <thead className="border-b border-line text-sm text-muted">
              <tr>
                <th scope="col" className="text-left font-normal">
                  Batter
                </th>
                <th scope="col" className={`${number} font-normal`}>
                  <abbr title="Runs" className="no-underline">R</abbr>
                </th>
                <th scope="col" className={`${number} font-normal`}>
                  <abbr title="Balls" className="no-underline">B</abbr>
                </th>
                <th scope="col" className={`${number} font-normal`}>4s</th>
                <th scope="col" className={`${number} font-normal`}>6s</th>
                <th scope="col" className={`${number} hidden w-16 font-normal sm:table-cell`}>
                  <abbr title="Strike rate" className="no-underline">SR</abbr>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {card.batters.map((b) => (
                <tr key={b.name} className="align-top">
                  <th scope="row" className="py-2 text-left font-semibold">
                    {b.name}
                    <span className="block text-sm font-normal text-muted">
                      {b.dismissal ?? "not out"}
                    </span>
                  </th>
                  <td className={`${number} font-bold`}>{b.runs}</td>
                  <td className={number}>{b.balls}</td>
                  <td className={number}>{b.fours}</td>
                  <td className={number}>{b.sixes}</td>
                  <td className={`${number} hidden w-16 sm:table-cell`}>
                    {b.strikeRate.toFixed(1)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="border-t border-line py-2">
            <b>Extras {extras.total}</b>{" "}
            {parts.length > 0 && (
              <span className="text-muted">
                ({parts.map(([count, word]) => `${word} ${count}`).join(", ")})
              </span>
            )}
          </p>

          <table className="mt-3 w-full">
            <caption className="sr-only">Bowling, {card.bowlingTeam}</caption>
            <thead className="border-b border-line text-sm text-muted">
              <tr>
                <th scope="col" className="text-left font-normal">
                  Bowler
                </th>
                <th scope="col" className={`${number} font-normal`}>
                  <abbr title="Overs" className="no-underline">O</abbr>
                </th>
                <th scope="col" className={`${number} font-normal`}>
                  <abbr title="Runs" className="no-underline">R</abbr>
                </th>
                <th scope="col" className={`${number} font-normal`}>
                  <abbr title="Wickets" className="no-underline">W</abbr>
                </th>
                <th scope="col" className={`${number} w-16 font-normal`}>
                  <abbr title="Runs per over" className="no-underline">Econ</abbr>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {card.bowlers.map((b) => (
                <tr key={b.name}>
                  <th scope="row" className="py-2 text-left font-semibold">
                    {b.name}
                  </th>
                  <td className={number}>{b.overs}</td>
                  <td className={number}>{b.runs}</td>
                  <td className={`${number} font-bold`}>{b.wickets}</td>
                  <td className={`${number} w-16`}>{b.economy.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {card.fallOfWickets.length > 0 && (
            <>
              <h4 className="mt-4 text-sm text-muted">Fall of wickets</h4>
              <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
                {card.fallOfWickets.map((w) => (
                  <li key={w.wicket}>
                    <b className="tabular-nums">
                      {w.runs}/{w.wicket}
                    </b>{" "}
                    {w.player}, {w.overs}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </section>
  );
}

/** Batting and bowling figures of both innings, the one being played first. */
export default function ScorecardTables({ scorecard }: { scorecard: Scorecard }) {
  return (
    <div className="divide-y-8 divide-page">
      {[...scorecard.innings].reverse().map((card) => (
        <Innings key={card.innings} card={card} />
      ))}
    </div>
  );
}
