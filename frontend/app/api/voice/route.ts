import type { NextRequest } from "next/server";

import { proxyLocalApi } from "@/lib/backend";
import { MAX_RECORDING_BYTES } from "@/lib/voice";

export function POST(request: NextRequest) {
  return proxyLocalApi(request, "/api/v1/voice/transcriptions", MAX_RECORDING_BYTES, {
    binary: true,
    timeout: 90_000,
  });
}
