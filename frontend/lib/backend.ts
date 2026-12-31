import type { NextRequest } from "next/server";

export const sessionCookie = "executive_session";

export function backendUrl(path: string) {
  return new URL(path, process.env.BACKEND_URL ?? "http://127.0.0.1:8000");
}

export function sessionHeaders(token: string | undefined) {
  const headers = new Headers();
  if (token && /^[A-Za-z0-9_-]{43}$/.test(token)) {
    headers.set("cookie", sessionCookie + "=" + token);
  }
  return headers;
}

async function readBoundedBody(stream: ReadableStream<Uint8Array> | null, limit: number) {
  if (!stream) return new ArrayBuffer(0);
  const reader = stream.getReader();
  const chunks: Uint8Array[] = [];
  let length = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      length += value.byteLength;
      if (length > limit) {
        await reader.cancel().catch(() => undefined);
        return null;
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const body = new Uint8Array(length);
  let position = 0;
  for (const chunk of chunks) {
    body.set(chunk, position);
    position += chunk.byteLength;
  }
  return body.buffer;
}

export async function proxyLocalApi(
  request: NextRequest,
  path: string,
  bodyLimit = 4096,
  { binary = false, timeout = 8000 }: { binary?: boolean; timeout?: number } = {},
) {
  const headers = sessionHeaders(request.cookies.get(sessionCookie)?.value);
  let body: ArrayBuffer | undefined;
  try {
    if (request.method === "POST") {
      const origin = request.headers.get("origin");
      if (!origin) return Response.json({ detail: "Request origin is required." }, { status: 403 });
      if (Number(request.headers.get("content-length")) > bodyLimit) {
        return Response.json({ detail: "Request is too large." }, { status: 413 });
      }
      const input = await readBoundedBody(request.body, bodyLimit);
      if (input === null) {
        return Response.json({ detail: "Request is too large." }, { status: 413 });
      }
      body = input;
      headers.set("origin", origin);
      headers.set("content-type", binary
        ? request.headers.get("content-type") ?? "application/octet-stream"
        : "application/json");
    }

    const upstream = await fetch(backendUrl(path), {
      method: request.method,
      cache: "no-store",
      headers,
      body,
      redirect: "error",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(timeout)]),
    });

    const responseHeaders = new Headers({ "cache-control": "no-store" });
    const contentType = upstream.headers.get("content-type");
    if (contentType) responseHeaders.set("content-type", contentType);
    const attachment = upstream.headers.get("content-disposition");
    if (attachment?.startsWith("attachment;")) {
      responseHeaders.set("content-disposition", attachment);
      responseHeaders.set("x-content-type-options", "nosniff");
    }
    const retryAfter = upstream.headers.get("retry-after");
    if (retryAfter && /^\d{1,8}$/.test(retryAfter)) responseHeaders.set("retry-after", retryAfter);
    for (const cookie of upstream.headers.getSetCookie()) {
      responseHeaders.append("set-cookie", cookie);
    }
    return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
  } catch {
    return Response.json({ detail: "The local API is unavailable." }, { status: 503 });
  }
}
