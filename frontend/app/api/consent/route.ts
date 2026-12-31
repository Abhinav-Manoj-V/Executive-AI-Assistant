import type { NextRequest } from "next/server";
import { proxyLocalApi } from "@/lib/backend";

const uuid = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i;
export function GET(request: NextRequest) {
  const path = request.nextUrl.searchParams.get("view") === "permissions" ? "permissions" : "approval-centre";
  return proxyLocalApi(request, "/api/v1/" + path);
}

export function POST(request: NextRequest) {
  const values = request.nextUrl.searchParams;
  const key = values.get("key") ?? "";
  const ledger = values.get("ledger");
  const action = values.get("action");
  if (ledger === "permission" && /^[a-z_]{1,32}$/.test(key)) {
    return proxyLocalApi(request, "/api/v1/permissions/" + key);
  }
  if (uuid.test(key) && (action === "decision" || action === "edit")) {
    const path = ledger === "live" ? "integrations" : ledger === "local" ? "productivity" : null;
    if (path) return proxyLocalApi(request, `/api/v1/${path}/approvals/${key}/${action}`, 24576, { timeout: 35000 });
  }
  return Response.json({ detail: "Review operation unavailable." }, { status: 404 });
}
