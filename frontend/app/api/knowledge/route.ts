import type { NextRequest } from "next/server";
import { proxyLocalApi } from "@/lib/backend";

const path = "/api/v1/documents";
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const invalid = () => Response.json({ detail: "Knowledge route unavailable." }, { status: 404 });

export function GET(request: NextRequest) {
  const query = request.nextUrl.searchParams;
  const action = query.get("action");
  if (action === "list") return proxyLocalApi(request, path);
  if (action === "sources") return proxyLocalApi(request, path + "/sources");
  const document = query.get("document") || "";
  const chunk = query.get("chunk") || "";
  if (action === "source" && uuid.test(document) && uuid.test(chunk)) {
    return proxyLocalApi(request, path + "/" + document + "/chunks/" + chunk);
  }
  return invalid();
}

export function POST(request: NextRequest) {
  const query = request.nextUrl.searchParams;
  const action = query.get("action");
  if (action === "upload") {
    const values = new URLSearchParams({
      kind: query.get("kind") || "",
      name: query.get("name") || "",
      visibility: query.get("visibility") || "private",
    });
    return proxyLocalApi(request, path + "/upload?" + values, 8 * 1024 * 1024, { binary: true, timeout: 35_000 });
  }
  if (action === "search" || action === "import") {
    return proxyLocalApi(request, path + "/" + action, 4096, { timeout: 35_000 });
  }
  const document = query.get("document") || "";
  if (uuid.test(document) && (action === "reindex" || action === "delete" || action === "share")) {
    return proxyLocalApi(request, path + "/" + document + "/" + action);
  }
  return invalid();
}
