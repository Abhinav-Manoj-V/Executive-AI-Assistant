import type { Citation } from "@/lib/knowledge";
import type { Action } from "@/lib/productivity";
import type { Visibility } from "@/lib/workspace";

export type ConversationItem = { id: string; title: string; updated_at: string };
export type Message = {
  id: string;
  ordinal: number;
  kind: "user" | "answer" | "clarification" | "proposal";
  content: string;
  citations?: Citation[];
};
export type Approval = {
  id: string;
  action: Action["action"];
  proposal: Action;
  status: "pending" | "approved" | "rejected" | "superseded" | "expired" | "failed";
  meeting_visibility: Visibility | null;
  supersedes_id: string | null;
  result: string | null;
};
export type Conversation = ConversationItem & { messages: Message[]; approvals: Approval[] };

export async function assistantApi<T>(
  query: Record<string, string> = {},
  payload?: object,
): Promise<T> {
  const path = "/api/assistant?" + new URLSearchParams(query);
  const response = await fetch(path, {
    cache: "no-store",
    ...(payload === undefined ? {} : {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    }),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : "The local assistant is unavailable.");
  }
  return data;
}
