export type Meeting = {
  id: string;
  title: string;
  held_at: string;
  series: string | null;
  attendees: string[];
  visibility: "private" | "workspace";
  revision: number;
  can_edit: boolean;
};

export type Evidence = { text: string; start_seconds?: number | null; end_seconds?: number | null };
export type MeetingAction = {
  id: string;
  line: number;
  title: string;
  explicit_owner: string | null;
  explicit_due: string | null;
  status: "pending" | "converted" | "rejected";
  task_id: string | null;
  task_status: "pending" | "completed" | null;
  reminder_id: string | null;
};

export type Source = {
  id: string;
  kind: "notes" | "audio" | "transcript";
  created_at: string;
  consent_at: string | null;
  state: "queued" | "processing" | "ready" | "failed";
  error: string | null;
  language: string | null;
  lines: Evidence[] | null;
  summary: { overview: number[]; discussions: number[]; decisions: number[] } | null;
  actions: MeetingAction[];
};

export type MeetingDetail = Meeting & { sources: Source[] };

export async function meetingApi<T>(query: Record<string, string> = {}, data?: object | Blob) {
  const response = await fetch("/api/meetings?" + new URLSearchParams(query), {
    method: data === undefined ? "GET" : "POST",
    cache: "no-store",
    headers: data === undefined ? undefined : { "Content-Type": data instanceof Blob ? data.type : "application/json" },
    body: data === undefined ? undefined : data instanceof Blob ? data : JSON.stringify(data),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof payload?.detail === "string" ? payload.detail : "Meeting service unavailable.");
  return payload as T;
}

export function localDateValue(value: string) {
  const date = new Date(value);
  return new Date(date.valueOf() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export function explain(error: unknown) {
  return error instanceof Error ? error.message : "Meeting service unavailable.";
}
