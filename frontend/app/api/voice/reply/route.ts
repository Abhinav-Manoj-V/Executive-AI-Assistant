import type { NextRequest } from "next/server";

import { proxyLocalApi } from "@/lib/backend";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function POST(request: NextRequest) {
  const conversation = request.nextUrl.searchParams.get("conversation");
  const message = request.nextUrl.searchParams.get("message");
  if (!conversation || !message || !uuid.test(conversation) || !uuid.test(message)) {
    return Response.json({ detail: "Reply unavailable." }, { status: 404 });
  }
  return proxyLocalApi(request, "/api/v1/voice/replies/" + conversation + "/" + message, 128, {
    timeout: 30000,
  });
}
