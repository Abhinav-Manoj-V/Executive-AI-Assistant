export type Provider = "google" | "microsoft";
export type Capability = { google_signin: boolean; assistant_mode: "mock" | "ollama" | "openai" | "disabled" };
export type Event = { id: string; revision: string | null; title: string; starts_at: string; ends_at: string;
  attendees: string[]; editable: boolean; all_day: boolean };
export type Mail = { id: string; thread_id?: string | null; subject: string; sender: string; preview: string };
export type MailThread = { id: string; messages: (Mail & { body: string })[] };
export type MailDraft = { recipient: string; subject: string; body: string; thread_id: string; reply_message_id: string };
export type DriveFile = { id: string; name: string; mime_type: string; modified_at: string | null; downloadable: boolean };
export type Approval = { id: string; provider: Provider; account: string; fingerprint: string; status: string;
  payload: Record<string, string | string[]>; receipt: string | null };

export async function integrationsApi<T>(action: string, provider?: Provider, body?: object, id?: string, query?: Record<string, string>): Promise<T> {
  const params = new URLSearchParams({ ...query, action });
  if (provider) params.set("provider", provider);
  if (id) params.set("id", id);
  const response = await fetch("/api/integrations?" + params, {
    cache: "no-store",
    ...(body === undefined ? {} : { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify(body) }),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof data?.detail === "string" ? data.detail : "The provider is unavailable.");
  return data as T;
}

export async function authorize(provider: Provider, purpose: "connect" | "signin" | "signup" | "link") {
  const { url } = await integrationsApi<{ url: string }>("start", provider, { purpose });
  openProviderConsent(provider, url);
}

export function openProviderConsent(provider: Provider, url: string) {
  const target = new URL(url);
  const hostname = provider === "google" ? "accounts.google.com" : "login.microsoftonline.com";
  if (target.protocol !== "https:" || target.host !== hostname) throw new Error("Invalid provider authorization URL.");
  window.location.assign(target);
}
