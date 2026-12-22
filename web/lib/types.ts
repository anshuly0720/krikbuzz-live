/** The JSON our API sends. The Python side is backend/app/realtime/messages.py and cricket/fold.py. */

export type Wicket = { kind: string; playerOut: string; fielder: string | null };

export type Score = {
  runs: number;
  wickets: number;
  overs: string;
  legalBalls: number;
  runRate: number;
  target: number | null;
  requiredRunRate: number | null;
};

export type Ball = {
  type: "ball";
  seq: number;
  matchId: string;
  loop: number; // which match: the demo starts a new one when a match ends
  innings: number;
  over: number; // counts from 0
  ball: number; // legal balls bowled in this over so far
  batter: string;
  nonStriker: string;
  bowler: string;
  runs: number;
  batRuns: number;
  extras: number;
  extrasType: "wide" | "noball" | "bye" | "legbye" | null;
  isLegal: boolean;
  wicket: Wicket | null;
  shot: string | null;
  score: Score; // after this ball
  commentary: string | null;
  ts: number;
};

export type MatchInfo = {
  id: string;
  title: string;
  teamA: string;
  teamB: string;
  oversPerInnings: number;
  status: string;
  loop: number;
  battingFirst: string | null;
};

export type MatchSummary = MatchInfo & {
  innings: number | null;
  score: Score | null;
  lastSeq: number;
};

export type User = { id: number; email: string; name: string; role: "fan" | "admin" };

export type ServerMessage =
  | Ball
  | { type: "hello"; matchId: string; instance: string; lastSeq: number; viewers: number }
  | { type: "viewers"; count: number }
  | { type: "loop_start"; loop: number }
  | { type: "match_end"; loop: number; result: string };
