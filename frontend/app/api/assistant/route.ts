import type { NextRequest } from "next/server";

import { proxyLocalApi } from "@/lib/backend";

const base = "/api/v1/assistant/conversations";
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function unavailable() {
  return Response.json({ detail: "Assistant operation unavailable." }, { status: 404 });
}

export function GET(request: NextRequest) {
  if (request.nextUrl.searchParams.get("usage") === "1") {
    return proxyLocalApi(request, "/api/v1/assistant/usage");
  }
  const id = request.nextUrl.searchParams.get("conversation");
  if (id === null) return proxyLocalApi(request, base);
  return uuid.test(id) ? proxyLocalApi(request, base + "/" + id) : unavailable();
}

export function POST(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const action = params.get("action");
  if (action === "create") return proxyLocalApi(request, base);

  const id = params.get("conversation");
  if (!id || !uuid.test(id)) return unavailable();
  const conversation = base + "/" + id;
  if (action === "send") return proxyLocalApi(request, conversation + "/messages", 24576, { timeout: 190_000 });

  const approval = params.get("approval");
  if (!approval || !uuid.test(approval)) return unavailable();
  if (action === "decision" || action === "edit") {
    return proxyLocalApi(request, conversation + "/approvals/" + approval + "/" + action, 24576);
  }
  return unavailable();
}
