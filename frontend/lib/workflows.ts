import type { Citation } from "@/lib/knowledge";

export type Source = "mock" | "google" | "microsoft";
export const sources: Record<Source, string> = { mock: "Mock", google: "Google Workspace", microsoft: "Microsoft Graph" };

export type Kind = "daily" | "prep" | "post" | "reminders";
export type Status = "queued" | "waiting_source" | "waiting_review" | "waiting_index" | "completed" | "failed";
export type Run = {
  id: string; kind: Kind; provider: Source; trigger: "manual" | "n8n"; status: Status;
  attempts: number; title: string | null; error: string | null; created_at: string; updated_at: string;
};

export type Section = {
  label: string;
  items: { label: string; detail: string | null; href: string | null; at: string | null }[];
};

export type RunDetail = Run & {
  result: {
    title?: string; sections?: Section[]; meeting_id?: string; knowledge_id?: string;
    draft?: { subject: string; body: string }; approved?: number; reminders?: number; delivered?: number;
  };
  steps: { name: string; status: "waiting" | "completed" | "failed"; updated_at: string }[];
  citations: Citation[];
  approval_id: string | null;
};

export type Notification = {
  id: string; kind: string; title: string; target_id: string | null;
  created_at: string; read_at: string | null;
};
export type Options = Record<"prep" | "post", { id: string; label: string; at: string }[]> & {
  scheduled_provider: Source; providers: Exclude<Source, "mock">[];
};
export type WorkflowOverview = { briefing: Run | null; unread: number; meeting: { id: string; title: string } | null };

export const kinds: Record<Kind, string> = {
  daily: "Executive briefing", prep: "Meeting preparation", post: "Meeting follow-up", reminders: "Reminder scan",
};

export const states: Record<Status, string> = {
  queued: "Queued", waiting_source: "Waiting for source", waiting_review: "Waiting for review",
  waiting_index: "Waiting for indexing", completed: "Completed", failed: "Failed",
};

export async function workflowApi<T>(action: string, id?: string, body?: object): Promise<T> {
  const params = new URLSearchParams({ action });
  if (id) params.set("id", id);
  const result = await fetch("/api/workflows?" + params, {
    method: body === undefined ? "GET" : "POST", cache: "no-store",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await result.json().catch(() => null);
  if (!result.ok) throw new Error(typeof data?.detail === "string" ? data.detail : "The workflow service is unavailable.");
  return data as T;
}

export function workflowError(error: unknown) {
  return error instanceof Error ? error.message : "The workflow service is unavailable.";
}
