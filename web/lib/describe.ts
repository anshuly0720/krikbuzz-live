/** Puts a ball into words and into the short notation of a scorer's book. */
import type { Ball } from "@/lib/types";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** "14.3" as fans say it. A wide or no-ball is shown as the ball that has to be bowled again. */
export const ballNumber = (ball: Ball) =>
  `${ball.over}.${ball.isLegal ? ball.ball : ball.ball + 1}`;

/** "4", "W", "2wd", a dot for no run */
export function notation(ball: Ball): string {
  if (ball.wicket) return "W";
  const short = { wide: "wd", noball: "nb", bye: "b", legbye: "lb" };
  if (ball.extrasType) return `${ball.runs > 1 ? ball.runs : ""}${short[ball.extrasType]}`;
  return ball.runs === 0 ? "•" : String(ball.runs);
}

/** "Four", "No run", "2 leg byes", "Wide" */
export function outcome(ball: Ball): string {
  if (ball.wicket) return "Out";
  switch (ball.extrasType) {
    case "wide":
      return ball.extras > 1 ? `Wide, ${ball.extras} runs` : "Wide";
    case "noball":
      return ball.batRuns ? `No-ball, ${plural(ball.batRuns, "run")} off the bat` : "No-ball";
    case "bye":
      return plural(ball.extras, "bye");
    case "legbye":
      return plural(ball.extras, "leg bye");
  }
  if (ball.batRuns === 4) return "Four";
  if (ball.batRuns === 6) return "Six";
  return ball.batRuns === 0 ? "No run" : plural(ball.batRuns, "run");
}

function howOut(ball: Ball): string {
  const { kind, playerOut, fielder } = ball.wicket!;
  switch (kind) {
    case "caught":
      return `${playerOut} is caught by ${fielder}`;
    case "stumped":
      return `${playerOut} is stumped by ${fielder}`;
    case "run out":
      return `${playerOut} is run out by ${fielder}`;
    case "lbw":
      return `${playerOut} is leg before wicket`;
    default:
      return `${playerOut} is ${kind}`;
  }
}

/** One line about a ball, made only from its data. Shown until the AI commentary arrives. */
export function describeBall(ball: Ball): string {
  const how = ball.shot ? capital(ball.shot) : "";
  if (ball.wicket) return [howOut(ball), how].filter(Boolean).join(". ") + ".";
  return [outcome(ball), how].filter(Boolean).join(". ") + ".";
}

/** What a screen reader says out loud. Null for the ordinary balls: hearing each is too much. */
export function announcement(ball: Ball): string | null {
  const { runs, wickets } = ball.score;
  const score = `${runs} for ${wickets}`;
  if (ball.wicket) return `Wicket. ${howOut(ball)}. ${score}.`;
  if (ball.batRuns === 4 || ball.batRuns === 6) return `${outcome(ball)} by ${ball.batter}. ${score}.`;
  if (ball.isLegal && ball.ball === 6) return `End of over ${ball.over + 1}. ${score}.`;
  return null;
}
