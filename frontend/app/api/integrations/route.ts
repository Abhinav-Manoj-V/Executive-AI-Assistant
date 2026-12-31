import type { NextRequest } from "next/server";
import { proxyLocalApi } from "@/lib/backend";

const base = "/api/v1/integrations";
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
const remoteKey = /^[A-Za-z0-9=_+\/\-]{1,350}$/;
const bad = () => Response.json({ detail: "Integration route unavailable." }, { status: 404 });

function route(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const action = params.get("action");
  const provider = params.get("provider");
  const key = params.get("id") ?? "";
  const valid = provider === "google" || provider === "microsoft";
  if (request.method === "GET") {
    if (action === "list") return proxyLocalApi(request, base);
    if (action === "approvals" || action === "capabilities") return proxyLocalApi(request, base + "/" + action);
    if (valid && (action === "inbox" || action === "calendar")) {
      const q = action === "inbox" ? params.get("q") : null;
      const search = q ? "?" + new URLSearchParams({ q }) : "";
      return proxyLocalApi(request, base + "/" + provider + "/records/" + action + search, 4096, { timeout: 59000 });
    }
    if (valid) {
      let path: string | undefined;
      const query = new URLSearchParams();
      if (action === "thread" && remoteKey.test(key)) {
        path = provider === "google" ? "/google/gmail/threads/" + encodeURIComponent(key) : "/microsoft/outlook/thread";
        if (provider === "microsoft") query.set("key", key);
      } else if (action === "availability") {
        path = "/" + provider + "/calendar/availability";
        for (const name of ["starts_at", "ends_at", "exclude"]) {
          const value = params.get(name);
          if (value) query.set(name, value);
        }
      } else if (provider === "google" && action === "drive") {
        path = "/google/drive/files";
        for (const name of ["q", "page"]) {
          const value = params.get(name);
          if (value) query.set(name, value);
        }
      } else if (provider === "google" && action === "download" && remoteKey.test(key)) {
        path = "/google/drive/files/" + encodeURIComponent(key) + "/download";
      }
      if (path) return proxyLocalApi(request, base + path + "?" + query, 4096, { timeout: 59000 });
    }
  } else {
    if (valid && (action === "start" || action === "disconnect" || action === "propose")) {
      return proxyLocalApi(request, base + "/" + provider + "/" + action, 24000);
    }
    if (valid && action === "thread-draft" && remoteKey.test(key)) {
      const message = params.get("message") ?? "";
      if (!remoteKey.test(message)) return bad();
      const path = provider === "google"
        ? "/google/gmail/threads/" + encodeURIComponent(key) + "/draft/" + encodeURIComponent(message)
        : "/microsoft/outlook/thread/draft?" + new URLSearchParams({ key, message });
      return proxyLocalApi(request, base + path, 4096, { timeout: 35000 });
    }
    if (action === "unlink") return proxyLocalApi(request, base + "/google/unlink");
    if (action === "decision" && uuid.test(key)) {
      return proxyLocalApi(request, base + "/approvals/" + key + "/decision", 4096, { timeout: 55000 });
    }
  }
  return bad();
}

export const GET = route;
export const POST = route;
