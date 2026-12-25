/**
 * Calls to our own API.
 * Why one place: it knows the base URL. In production that is "" (same address: Caddy passes
 * /api and /ws on). In local `npm run dev` it is http://localhost:8080.
 */
import type {
  AdminOverview,
  Answer,
  Ball,
  Bucket,
  ChatMessage,
  InningsSummary,
  LeaderRow,
  MatchInfo,
  MatchSummary,
  OverRef,
  Prediction,
  SystemStatus,
  User,
} from "@/lib/types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

/** An error with a message that can be shown to the user as it is. */
export class ApiError extends Error {
  constructor(
    readonly status: number, // 0 = we never got an answer
    readonly code: string,
    message: string,
    readonly retryAfter = 0, // seconds, when we sent too much
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_BASE + path, {
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
      ...init,
    });
  } catch {
    throw new ApiError(0, "no_connection", "Can't reach the server. Check your connection.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    if (detail?.message) {
      const wait = Number(response.headers.get("Retry-After")) || 0;
      throw new ApiError(response.status, detail.code, detail.message, wait);
    }
    if (response.status === 422)
      throw new ApiError(422, "invalid", "Something in the form isn't right. Check each field.");
    throw new ApiError(response.status, "server_error", "The server has a problem. Try again.");
  }
  return body as T;
}

const bearer = (token?: string): Record<string, string> =>
  token ? { Authorization: `Bearer ${token}` } : {};

function post<T>(
  path: string,
  body: unknown,
  token?: string,
  init: RequestInit = {},
): Promise<T> {
  return request<T>(path, {
    ...init,
    method: "POST",
    headers: { "Content-Type": "application/json", ...bearer(token) },
    body: JSON.stringify(body),
  });
}

export const getMatches = async () =>
  (await request<{ matches: MatchSummary[] }>("/api/matches")).matches;

export const getMatch = async (id: string) =>
  (await request<{ match: MatchInfo }>(`/api/matches/${id}`)).match;

export const getBalls = async (id: string, since = 0) =>
  (await request<{ balls: Ball[] }>(`/api/matches/${id}/balls?since=${since}`)).balls;

export type MyPredictions = { predictions: Prediction[]; standing: LeaderRow | null };

export const getMyPredictions = (id: string, token: string) =>
  request<MyPredictions>(`/api/matches/${id}/predictions`, { headers: bearer(token) });

export const predict = async (id: string, token: string, over: OverRef, bucket: Bucket) =>
  (
    await post<{ prediction: Prediction }>(
      `/api/matches/${id}/predictions`,
      { ...over, bucket },
      token,
    )
  ).prediction;

export const getLeaderboard = async (id: string) =>
  (await request<{ leaderboard: LeaderRow[] }>(`/api/matches/${id}/leaderboard`)).leaderboard;

export const getChat = async (id: string) =>
  (await request<{ messages: ChatMessage[] }>(`/api/matches/${id}/chat`)).messages;

export const sendChat = async (id: string, token: string, text: string) =>
  (await post<{ message: ChatMessage }>(`/api/matches/${id}/chat`, { text }, token)).message;

export const getSummaries = async (id: string) =>
  (await request<{ summaries: InningsSummary[] }>(`/api/matches/${id}/summaries`)).summaries;

/** The server gives up on the AI after 9 seconds, so we wait a little longer than that. */
export const ask = (id: string, question: string, token?: string) =>
  post<Answer>(`/api/matches/${id}/ask`, { question }, token, {
    signal: AbortSignal.timeout(14_000),
  });

export type Session = { token: string; user: User };

/** Wicket alerts. The answer says until when they are on (a time in ms). */
export const getPushKey = () =>
  request<{ publicKey: string }>("/api/push/key").then((body) => body.publicKey);

export const subscribe = (matchId: string, subscription: PushSubscriptionJSON, token?: string) =>
  post<{ until: number }>("/api/push/subscribe", { ...subscription, matchId }, token).then(
    (body) => body.until,
  );

export const unsubscribe = (endpoint: string) =>
  request<null>("/api/push/subscribe", {
    method: "DELETE",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ endpoint }),
  });

/** What the admin page can tell the simulator to do. */
export type Command =
  | { action: "event"; event: "four" | "six" | "wicket" | "wide" | "noball" }
  | { action: "speed"; intervalMs: number }
  | { action: "next" | "pause" | "resume" | "reset" };

export const simulate = (matchId: string, command: Command, token: string) =>
  post<{ accepted: true }>(`/api/matches/${matchId}/simulate`, command, token);

export const getStatus = () => request<SystemStatus>("/api/status");

export const getOverview = (token: string) =>
  request<AdminOverview>("/api/admin/overview", { headers: bearer(token) });

export const login = (email: string, password: string) =>
  post<Session>("/api/auth/login", { email, password });

export const signup = (name: string, email: string, password: string) =>
  post<Session>("/api/auth/signup", { name, email, password });

/** ws:// or wss:// address of the live feed, starting after ball `since`. */
export function liveUrl(matchId: string, since: number): string {
  const base = (API_BASE || window.location.origin).replace(/^http/, "ws");
  return `${base}/ws?matchId=${encodeURIComponent(matchId)}&since=${since}`;
}
