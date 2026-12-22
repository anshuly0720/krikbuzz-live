import { expect, it } from "vitest";

import { announcement, ballNumber, describeBall, notation } from "@/lib/describe";
import type { Ball } from "@/lib/types";

import { MATCHES } from "./matches";

const balls = MATCHES.flatMap((match) => match.balls);
const plain: Ball = {
  ...balls[0],
  over: 14,
  ball: 3,
  batter: "Arjun Rao",
  runs: 0,
  batRuns: 0,
  extras: 0,
  extrasType: null,
  isLegal: true,
  wicket: null,
  shot: null,
  score: { ...balls[0].score, runs: 127, wickets: 4 },
};
const extra = (extrasType: Ball["extrasType"], extras: number, batRuns = 0): Ball => ({
  ...plain, extrasType, extras, batRuns, runs: extras + batRuns, isLegal: extrasType !== "wide" && extrasType !== "noball",
});
const wicket = { kind: "caught", playerOut: "Arjun Rao", fielder: "Zaid Ansari" };

it("writes balls like a scorer does", () => {
  const four = { ...plain, runs: 4, batRuns: 4 };
  const all = [plain, four, extra("wide", 1), extra("wide", 2), extra("noball", 1, 4), extra("legbye", 2), { ...plain, wicket }];
  expect(all.map(notation)).toEqual(["•", "4", "wd", "2wd", "5nb", "2lb", "W"]);
});

it("numbers a wide as the ball that is bowled again", () => {
  expect(ballNumber(plain)).toBe("14.3");
  expect(ballNumber({ ...extra("wide", 1), ball: 3 })).toBe("14.4");
});

it("describes a ball in one sentence or two", () => {
  expect(describeBall({ ...plain, runs: 4, batRuns: 4, shot: "cut past point" })).toBe("Four. Cut past point.");
  expect(describeBall({ ...plain, wicket, shot: "skied to long-on" })).toBe("Arjun Rao is caught by Zaid Ansari. Skied to long-on.");
  expect(describeBall(extra("legbye", 2))).toBe("2 leg byes.");
  for (const ball of balls) expect(describeBall(ball)).not.toMatch(/null|undefined/);
});

it("announces only what a fan would shout about", () => {
  expect(announcement(plain)).toBeNull();
  expect(announcement({ ...plain, wicket })).toBe("Wicket. Arjun Rao is caught by Zaid Ansari. 127 for 4.");
  expect(announcement({ ...plain, runs: 6, batRuns: 6 })).toBe("Six by Arjun Rao. 127 for 4.");
  expect(announcement({ ...plain, ball: 6 })).toBe("End of over 15. 127 for 4.");
});
