import { QueryClient } from "@tanstack/react-query";

export type Role = "owner" | "maintainer" | "viewer";
export interface Account {
  id: string;
  email: string;
  email_verified: false;
  expires_at: string;
  csrf_token: string;
}
export interface Repository {
  id: string;
  display_name: string;
  source_kind: "github" | "local";
  source_locator: string;
  default_ref: string | null;
  created_at: string;
  role: Role;
  indexing_status: string;
}

export const client = new QueryClient({
  defaultOptions: {
    queries: { retry: false, refetchInterval: 30000, staleTime: 0, gcTime: 0 },
  },
});
const channel =
  typeof BroadcastChannel === "undefined"
    ? null
    : new BroadcastChannel("repomind-auth");
if (channel) channel.onmessage = () => window.location.reload();

export function switchSession(user: Account | null, notify = true) {
  void client.cancelQueries({ queryKey: ["me"] });
  client.removeQueries({
    predicate: (query) => query.queryKey[0] === "repository",
  });
  client.setQueryData(["me"], user);
  if (notify) channel?.postMessage("changed");
}

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(
      (
        {
          401: "Sign in again to continue.",
          403: "Access denied. Refresh to check your session and permissions.",
          404: "This record is unavailable or you no longer have access.",
          409: "This change conflicts with an existing record or limit.",
          413: "The request is too large.",
          422: "Check the fields and try again.",
          429: "Too many attempts. Wait a minute and try again.",
          503: "A required service is unavailable. Please try again shortly.",
        } as Record<number, string>
      )[status] ?? "Could not complete the request. Please try again.",
    );
  }
}

export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  session?: Account,
  commandKey?: string,
): Promise<T> {
  const headers: Record<string, string> = { "X-RepoMind": "1" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (session) headers["X-CSRF-Token"] = session.csrf_token;
  if (commandKey) headers["Idempotency-Key"] = commandKey;
  let response: Response;
  try {
    response = await fetch("/api/v1" + path, {
      method,
      headers,
      body: JSON.stringify(body),
      credentials: "same-origin",
      cache: "no-store",
      signal: AbortSignal.timeout(
        path.endsWith("/analysis/github")
          ? 65000
          : path.endsWith("/analysis/review")
            ? 35000
            : 10000,
      ),
    });
  } catch {
    throw new ApiError(503);
  }
  if (!response.ok) {
    if (response.status === 401 && path.startsWith("/repositories"))
      switchSession(null, false);
    throw new ApiError(response.status);
  }
  return response.status === 204
    ? (undefined as T)
    : (response.json() as Promise<T>);
}

export async function me(): Promise<Account | null> {
  try {
    return await api<Account | null>("/me?optional=true");
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null;
    throw e;
  }
}
