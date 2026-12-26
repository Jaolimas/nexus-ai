import "server-only";
import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { cache } from "react";
import type { CurrentUser } from "./api";

const apiBaseUrl = process.env.API_BASE_URL ?? "http://127.0.0.1:8000";

async function get(path: string): Promise<Response> {
  return fetch(`${apiBaseUrl}/api/v1${path}`, {
    headers: { cookie: (await cookies()).toString() },
    cache: "no-store",
    signal: AbortSignal.timeout(8000),
  });
}

export type SessionResult =
  | { state: "authenticated"; user: CurrentUser }
  | { state: "anonymous" }
  | { state: "unavailable" };

/** Uma leitura por requisição, mesmo quando o layout e a página precisam dela. */
export const readSession = cache(async (): Promise<SessionResult> => {
  try {
    const response = await get("/auth/me");
    if (response.ok)
      return {
        state: "authenticated",
        user: (await response.json()) as CurrentUser,
      };
    return { state: response.status === 401 ? "anonymous" : "unavailable" };
  } catch {
    return { state: "unavailable" };
  }
});

/** Na demonstração a entrada não pede senha. */
export async function isDemo(): Promise<boolean> {
  try {
    const response = await get("/auth/options");
    return response.ok && ((await response.json()) as { demo: boolean }).demo;
  } catch {
    return false;
  }
}

/** Lê dados para uma página. `null` significa sem permissão; outras falhas vão para error.tsx. */
export async function load<T>(path: string): Promise<T | null> {
  const response = await get(path);
  if (response.ok) return (await response.json()) as T;
  if (response.status === 401) redirect("/login");
  if (response.status === 403) return null;
  if (response.status === 404) notFound();
  throw new Error(`A API respondeu ${response.status} em ${path}`);
}
