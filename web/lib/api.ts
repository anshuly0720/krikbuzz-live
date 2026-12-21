/**
 * Tiny API client.
 * Why: one place that knows the API base URL. In production it is "" (same origin:
 * Caddy proxies /api and /ws). In local `npm run dev` it is http://localhost:8080.
 */
export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export type Health = { ok: boolean; instance: string | null };

export async function getHealth(): Promise<Health> {
  const res = await fetch(apiUrl("/api/health"), { cache: "no-store" });
  const body = (await res.json()) as { status?: string };
  return { ok: res.ok && body.status === "ok", instance: res.headers.get("x-instance-id") };
}