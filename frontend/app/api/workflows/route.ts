import type { NextRequest } from "next/server";
import { proxyLocalApi } from "@/lib/backend";

const base = "/api/v1/workflows";
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const invalid = () => Response.json({ detail: "Workflow route unavailable." }, { status: 404 });

export function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const action = params.get("action");
  if (action === "list") return proxyLocalApi(request, base);
  if (action === "options" || action === "notifications") return proxyLocalApi(request, base + "/" + action);
  const id = params.get("id") || "";
  return action === "detail" && uuid.test(id) ? proxyLocalApi(request, base + "/" + id) : invalid();
}

export function POST(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const action = params.get("action");
  if (action === "run") return proxyLocalApi(request, base + "/run");
  const id = params.get("id") || "";
  if (!uuid.test(id)) return invalid();
  if (action === "retry" || action === "draft-approval") return proxyLocalApi(request, base + "/" + id + "/" + action, 24576);
  if (action === "read") return proxyLocalApi(request, base + "/notifications/" + id + "/read");
  return invalid();
}
