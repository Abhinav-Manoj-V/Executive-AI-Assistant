import type { NextRequest } from "next/server";
import { backendUrl, sessionCookie, sessionHeaders } from "@/lib/backend";

export async function oauthCallback(request: NextRequest, provider: "google" | "microsoft") {
  const flow = request.cookies.get("executive_oauth")?.value;
  const session = request.cookies.get(sessionCookie)?.value;
  const headers = sessionHeaders(session);
  if (flow && /^[A-Za-z0-9_-]{43}$/.test(flow)) {
    headers.set("cookie", [headers.get("cookie"), "executive_oauth=" + flow].filter(Boolean).join("; "));
  }
  headers.set("content-type", "application/json");
  const query = request.nextUrl.searchParams;
  const lengths = { state: 150, code: 4096, error: 120 };
  const failure = session ? "/integrations?oauth=failed" : "/login?oauth=failed";
  const cookies: string[] = [];
  let destination = failure;
  try {
    const response = await fetch(backendUrl("/api/v1/integrations/" + provider + "/callback"), {
      method: "POST", headers, cache: "no-store", redirect: "error", signal: AbortSignal.timeout(28000),
      body: JSON.stringify(Object.fromEntries(Object.entries(lengths).map(([key, limit]) =>
        [key, (query.get(key) ?? "").slice(0, limit + 1)]))),
    });
    if (response.ok) {
      const value = (await response.json()).destination;
      if (["/", "/setup", "/integrations?oauth=connected", "/integrations?oauth=failed", "/login?oauth=failed", "/setup?oauth=connected", "/setup?oauth=failed",
        "/connected-applications?oauth=connected", "/connected-applications?oauth=failed"].includes(value)) {
        destination = value;
        cookies.push(...response.headers.getSetCookie());
      }
    }
  } catch { /* Redirect to the local error page without exposing the authorization response. */ }
  const response = new Response(null, {
    status: 303, headers: { location: destination, "cache-control": "no-store", "referrer-policy": "no-referrer" },
  });
  for (const cookie of cookies) response.headers.append("set-cookie", cookie);
  return response;
}
