import type { NextRequest } from "next/server";

import { proxyLocalApi } from "@/lib/backend";

export function GET(request: NextRequest) {
  return proxyLocalApi(request, "/api/v1/applications");
}

export function POST(request: NextRequest) {
  const key = request.nextUrl.searchParams.get("key") ?? "";
  const action = request.nextUrl.searchParams.get("action") ?? "";
  if (!/^[a-z_]{1,24}$/.test(key) || !["connect", "mock", "disconnect", "revoke"].includes(action)) {
    return Response.json({ detail: "Application action unavailable." }, { status: 404 });
  }
  return proxyLocalApi(request, `/api/v1/applications/${key}/${action}`);
}
