import type { NextRequest } from "next/server";

import { proxyLocalApi } from "@/lib/backend";

const prefix = "/api/v1/productivity/";
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const reads = new Set(["mail", "events", "availability", "tasks", "reminders", "approvals", "status"]);
const writes = new Set(["demo", "tasks", "reminders", "approvals"]);
const queryKeys = ["folder", "query", "important", "day", "days", "starts_at", "ends_at", "exclude"];

function missing() {
  return Response.json({ detail: "Productivity operation unavailable." }, { status: 404 });
}

export function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const resource = params.get("resource");
  const id = params.get("id");
  if (!resource || !reads.has(resource) || id && (resource !== "mail" || !uuid.test(id))) return missing();
  const query = new URLSearchParams();
  for (const key of queryKeys) {
    const value = params.get(key);
    if (value !== null) query.set(key, value);
  }
  return proxyLocalApi(request, prefix + resource + (id ? "/" + id : "") + "?" + query);
}

export function POST(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const resource = params.get("resource");
  const id = params.get("id");
  const action = params.get("action");
  if (!resource || !writes.has(resource)) return missing();
  if (!id && !action) return proxyLocalApi(request, prefix + resource, 24576);
  if (!id || !uuid.test(id)) return missing();
  if (resource === "approvals" && (action === "edit" || action === "decision")) {
    return proxyLocalApi(request, prefix + resource + "/" + id + "/" + action, 24576);
  }
  if (!action && (resource === "tasks" || resource === "reminders")) {
    return proxyLocalApi(request, prefix + resource + "/" + id);
  }
  return missing();
}
