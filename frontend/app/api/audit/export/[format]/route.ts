import type { NextRequest } from "next/server";
import { backendUrl, sessionCookie, sessionHeaders } from "@/lib/backend";

export async function GET(request: NextRequest, context: { params: Promise<{ format: string }> }) {
  const { format } = await context.params;
  if (format !== "csv" && format !== "print") return new Response(null, { status: 404 });
  const response = await fetch(backendUrl("/api/v1/audit/export/" + format + request.nextUrl.search), {
    cache: "no-store", headers: sessionHeaders(request.cookies.get(sessionCookie)?.value),
    signal: AbortSignal.timeout(12000),
  }).catch(() => null);
  if (!response) return Response.json({ detail: "Audit export is unavailable." }, { status: 503 });
  const headers = new Headers({ "cache-control": "no-store", "x-content-type-options": "nosniff" });
  for (const name of ["content-type", "content-disposition", "content-security-policy"]) {
    const value = response.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(response.body, { status: response.status, headers });
}
