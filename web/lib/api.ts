/**
 * Calls to our own API.
 * Why one place: it knows the base URL. In production that is "" (same address: Caddy passes
 * /api and /ws on). In local `npm run dev` it is http://localhost:8080.
 */
import type { Ball, MatchInfo, MatchSummary, User } from "@/lib/types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

/** An error with a message that can be shown to the user as it is. */
export class ApiError extends Error {
  constructor(
    readonly status: number, // 0 = we never got an answer
    readonly code: string,
    message: string,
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
    if (detail?.message) throw new ApiError(response.status, detail.code, detail.message);
    if (response.status === 422)
      throw new ApiError(422, "invalid", "Something in the form isn't right. Check each field.");
    throw new ApiError(response.status, "server_error", "The server has a problem. Try again.");
  }
  return body as T;
}

function post<T>(path: string, body: unknown, token?: string): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
}

export const getMatches = async () =>
  (await request<{ matches: MatchSummary[] }>("/api/matches")).matches;

export const getMatch = async (id: string) =>
  (await request<{ match: MatchInfo }>(`/api/matches/${id}`)).match;

export const getBalls = async (id: string, since = 0) =>
  (await request<{ balls: Ball[] }>(`/api/matches/${id}/balls?since=${since}`)).balls;

export type Session = { token: string; user: User };

export const login = (email: string, password: string) =>
  post<Session>("/api/auth/login", { email, password });

export const signup = (name: string, email: string, password: string) =>
  post<Session>("/api/auth/signup", { name, email, password });

/** ws:// or wss:// address of the live feed, starting after ball `since`. */
export function liveUrl(matchId: string, since: number): string {
  const base = (API_BASE || window.location.origin).replace(/^http/, "ws");
  return `${base}/ws?matchId=${encodeURIComponent(matchId)}&since=${since}`;
}
