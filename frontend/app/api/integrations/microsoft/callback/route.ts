import type { NextRequest } from "next/server";
import { oauthCallback } from "@/lib/oauth-callback";

export function GET(request: NextRequest) { return oauthCallback(request, "microsoft"); }
