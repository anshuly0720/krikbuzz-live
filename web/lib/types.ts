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
  commentary: string | null; // null: the AI is still writing it
  commentarySource: "ai" | "prepared" | null;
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

export type OverRef = { innings: number; over: number };

export type Bucket = "0-5" | "6-10" | "11+";

export type Prediction = OverRef & {
  id: number;
  loop: number;
  bucket: Bucket;
  status: "pending" | "scored" | "void"; // void: the over was never bowled
  points: number | null;
};

export type LeaderRow = {
  rank: number;
  userId: number;
  name: string;
  points: number;
  predictions: number;
  exact: number;
};

export type ChatMessage = { id: number; userId: number; name: string; text: string; ts: number };

/** A finished innings in a headline and three sentences. */
export type InningsSummary = {
  loop: number;
  innings: number;
  headline: string;
  highlights: string[];
  source: "ai" | "prepared"; // prepared: built from the scorecard by our code
};

export type Commentary = { ballSeq: number; text: string; source: "ai" | "prepared" };

export type Answer = {
  answer: string;
  source: "scorecard" | "ai" | "none";
  refused: boolean;
};

export type SystemStatus = {
  instance: string; // the API instance that answered
  db: boolean;
  redis: boolean;
  lastBallAgeMs: number | null;
  viewers: Record<string, number> | null; // live connections per API instance
  time: number;
};

export type AdminOverview = {
  ai: { job: string; model: string; requests: number; ok: number; ms: number }[]; // last 24 hours
  wicketAlerts: number;
};

export type ServerMessage =
  | Ball
  | { type: "hello"; matchId: string; instance: string; lastSeq: number; viewers: number }
  | { type: "viewers"; count: number }
  | { type: "chat"; message: ChatMessage }
  | { type: "leaderboard"; leaderboard: LeaderRow[] }
  | (OverRef & { type: "over_complete"; loop: number; runs: number; bucket: Bucket })
  | ({ type: "commentary" } & Commentary)
  | ({ type: "innings_summary" } & InningsSummary)
  | { type: "loop_start"; loop: number }
  | { type: "match_end"; loop: number; result: string };
