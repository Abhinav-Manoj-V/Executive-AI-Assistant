export type Citation = {
  document_id: string;
  chunk_id: string;
  title: string;
  kind: string;
  locator: string;
  quote: string;
};

export type Answer = {
  message: string;
  mode: "extractive" | "ollama" | "no_evidence";
  citations: Citation[];
};

export type DocumentCard = {
  id: string;
  title: string;
  kind: string;
  visibility: "private" | "workspace";
  state: "queued" | "indexing" | "ready" | "failed";
  revision: number;
  error?: string | null;
};

export type SourceOption = {
  kind: "email" | "meeting_transcript" | "meeting_summary" | "conversation";
  id: string;
  title: string;
  workspace_shareable: boolean;
};

export type SourceExcerpt = {
  id: string;
  title: string;
  kind: string;
  locator: string;
  content: string;
};

export const labels: Record<string, string> = {
  pdf: "PDF", text: "Text", docx: "Word", email: "Email",
  meeting_transcript: "Meeting transcript", meeting_summary: "Meeting summary", conversation: "Conversation",
};

export function sourceUrl(item: Citation) {
  return "/knowledge/source?" + new URLSearchParams({ document: item.document_id, chunk: item.chunk_id });
}

export async function knowledgeApi<T>(action: string, query: Record<string, string> = {}, body?: Blob | object): Promise<T> {
  const response = await fetch("/api/knowledge?" + new URLSearchParams({ ...query, action }), {
    method: body === undefined ? "GET" : "POST",
    cache: "no-store",
    headers: body === undefined ? undefined : { "Content-Type": body instanceof Blob ? body.type : "application/json" },
    body: body === undefined ? undefined : body instanceof Blob ? body : JSON.stringify(body),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof payload?.detail === "string" ? payload.detail : "The knowledge service is unavailable.");
  return payload as T;
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "The knowledge service is unavailable.";
}
