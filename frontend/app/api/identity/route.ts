import type { NextRequest } from "next/server";

import { proxyLocalApi } from "@/lib/backend";

const mutations = new Set([
  "auth/login", "auth/logout", "auth/register", "workspaces/switch",
  "me/settings", "me/profile", "me/password", "workspace/policy",
  "me/email-verification/request", "me/email-verification/confirm",
  "auth/password-reset/request", "auth/password-reset/confirm", "onboarding/step",
]);

export async function POST(request: NextRequest) {
  const action = request.nextUrl.searchParams.get("action");
  if (!action || !mutations.has(action)) {
    return Response.json({ detail: "Action unavailable." }, { status: 404 });
  }
  return proxyLocalApi(request, "/api/v1/" + action);
}
