import type { NextRequest } from "next/server";
import { proxyLocalApi } from "@/lib/backend";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function relay(request: NextRequest) {
  const search = request.nextUrl.searchParams;
  const meeting = search.get("meeting");
  const source = search.get("source");
  const action = search.get("action");
  const kind = search.get("kind");
  const q = search.get("q");
  const path = "/api/v1/meetings";
  const invalid = () => Response.json({ detail: "Meeting route unavailable." }, { status: 404 });

  if ([meeting, source, action].some((id) => id !== null && !uuid.test(id))) return invalid();
  if (request.method === "GET") {
    if (source || action || kind) return invalid();
    return proxyLocalApi(request, meeting ? path + "/" + meeting : path + "?" + new URLSearchParams(q ? { q } : {}));
  }
  if (kind) {
    if (!meeting || source || action || !["notes", "transcript", "audio"].includes(kind)) return invalid();
    return proxyLocalApi(request, path + "/" + meeting + "/sources?" + new URLSearchParams({
      kind, consent: search.get("consent") === "true" ? "true" : "false",
    }), kind === "audio" ? 24 * 1024 * 1024 : 256 * 1024, { binary: true, timeout: 35000 });
  }
  if (meeting && source && !action) return proxyLocalApi(request, path + "/" + meeting + "/sources/" + source + "/retry");
  if (meeting && action && !source) return proxyLocalApi(request, path + "/" + meeting + "/actions/" + action);
  if (source || action) return invalid();
  return proxyLocalApi(request, meeting ? path + "/" + meeting : path, 32768);
}

export const GET = relay;
export const POST = relay;
