"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { authorize, integrationsApi, type Approval, type DriveFile, type Event, type Mail, type MailDraft, type MailThread, type Provider } from "@/lib/integrations";

type Account = { provider: Provider; configured: boolean; account: string | null; scopes: string[]; mail_account: string | null; calendar_account: string | null; drive_account?: string | null };
type Connections = { connections: Account[]; google_linked: boolean };
const brands = { google: "Google Workspace", microsoft: "Microsoft Graph" };
const titles: Record<string, string> = { send_email: "Send email", create_event: "Create calendar event",
  update_event: "Change calendar event", cancel_event: "Cancel calendar event" };
const box = "min-w-0 rounded-xl border border-border bg-white p-4";
const button = "rounded-lg border border-border px-3 py-2 text-sm font-medium hover:border-accent disabled:opacity-50";
const primary = button + " bg-accent text-white";
const field = "mt-1 w-full rounded-lg border border-border bg-white p-2 text-sm";
const errorText = (error: unknown) => error instanceof Error ? error.message : "The provider is unavailable.";

function dateField(value: string) {
  const at = new Date(value);
  return new Date(at.valueOf() - at.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

function ProviderPanel({ item, changed }: { item: Account; changed: () => Promise<void> }) {
  const provider = item.provider;
  const [mail, setMail] = useState<Mail[] | null>(null);
  const [thread, setThread] = useState<MailThread | null>(null);
  const [draft, setDraft] = useState<MailDraft | null>(null);
  const [available, setAvailable] = useState<string | null>(null);
  const [drive, setDrive] = useState<{ files: DriveFile[]; next_page: string | null } | null>(null);
  const [driveSearch, setDriveSearch] = useState("");
  const [notice, setNotice] = useState("");
  const [events, setEvents] = useState<Event[] | null>(null);
  const [edit, setEdit] = useState<Event | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ payload: string; id: string } | null>(null);

  async function perform(operation: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    setNotice("");
    try { await operation(); } catch (error) { setError(errorText(error)); } finally { setBusy(false); }
  }

  async function propose(payload: object) {
    const key = JSON.stringify(payload);
    if (pending.current?.payload !== key) pending.current = { payload: key, id: crypto.randomUUID() };
    await integrationsApi("propose", provider, { request_id: pending.current.id, payload });
    pending.current = null;
    await changed();
    setNotice("Request is in the live approval queue.");
  }

  function email(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    void perform(async () => {
      await propose({ action: "send_email", ...fields,
        ...(draft && { thread_id: draft.thread_id, reply_message_id: draft.reply_message_id }) });
      setDraft(null);
      form.reset();
    });
  }

  function calendar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void perform(async () => {
      await propose({
        action: edit ? "update_event" : "create_event",
        ...(edit ? { event_id: edit.id, revision: edit.revision } : {}),
        title: form.get("title"), starts_at: new Date(String(form.get("start"))).toISOString(),
        ends_at: new Date(String(form.get("end"))).toISOString(),
        attendees: String(form.get("attendees")).split(",").map((name) => name.trim()).filter(Boolean),
      });
      setEdit(null);
    });
  }

  function checkAvailability(form: HTMLFormElement | null) {
    if (!form) return;
    const fields = new FormData(form);
    void perform(async () => {
      setAvailable(null);
      const startsAt = new Date(String(fields.get("start")));
      const endsAt = new Date(String(fields.get("end")));
      if (!Number.isFinite(startsAt.valueOf()) || !Number.isFinite(endsAt.valueOf()) || endsAt <= startsAt) {
        throw new Error("Choose a valid start and end time.");
      }
      const result = await integrationsApi<{ available: boolean; busy: { starts_at: string; ends_at: string }[] }>(
        "availability", provider, undefined, undefined,
        { starts_at: startsAt.toISOString(), ends_at: endsAt.toISOString(), ...(edit && { exclude: edit.id }) },
      );
      setAvailable(result.available ? (provider === "google" ? "Available on your primary Google Calendar." : "Available on your primary Microsoft Calendar.")
        : "Busy during this interval: " + result.busy.slice(0, 5).map(span =>
            new Date(span.starts_at).toLocaleString() + " to " + new Date(span.ends_at).toLocaleString()).join(", "));
    });
  }

  async function findDrive(query: string, page?: string) {
    const response = await integrationsApi<{ files: DriveFile[]; next_page: string | null }>(
      "drive", "google", undefined, undefined, { q: query, ...(page && { page }) },
    );
    setDrive(response);
  }

  return (
    <section id={provider === "google" ? "google-workspace" : "microsoft-workspace"} className={box + " space-y-3"} aria-label={brands[provider]}>
      <h2 className="text-lg font-semibold">{brands[provider]}</h2>
      <p className="break-words text-sm text-muted-foreground">{item.account ?? (item.mail_account || item.calendar_account ? "Application grants" : item.configured ? "Disconnected" : "Provider setup required")}</p>
      {!item.account && !item.mail_account && !item.calendar_account && !item.drive_account && (
        provider === "microsoft"
          ? <Link className={button + " inline-block"} href="/connected-applications">Manage Microsoft connections</Link>
          : <button className={button} type="button" disabled={busy || !item.configured}
              onClick={() => void perform(() => authorize(provider, "connect"))}>Connect {brands[provider]}</button>
      )}
      {(item.account || item.mail_account || item.calendar_account || item.drive_account) && <>
        {item.mail_account && item.mail_account !== item.account && <p className="break-words text-sm">Mail account · {item.mail_account}</p>}
        {item.calendar_account && item.calendar_account !== item.account && <p className="break-words text-sm">Calendar account · {item.calendar_account}</p>}
        <div className="flex flex-wrap gap-2">
          {item.mail_account && <button className={button} type="button" disabled={busy}
            onClick={() => void perform(async () => setMail(await integrationsApi<Mail[]>("inbox", provider)))}>Load inbox</button>}
          {item.calendar_account && <button className={button} type="button" disabled={busy}
            onClick={() => void perform(async () => setEvents(await integrationsApi<Event[]>("calendar", provider)))}>Load calendar</button>}
          {item.account && <button className={button} type="button" disabled={busy} onClick={() => void perform(async () => {
            await integrationsApi("disconnect", provider, {}); setMail(null); setEvents(null); setEdit(null); setThread(null); setDraft(null); await changed();
          })}>Disconnect shared grant</button>}
        </div>
        {item.mail_account && <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
          event.preventDefault();
          const q = String(new FormData(event.currentTarget).get("q") ?? "").trim();
          void perform(async () => { setThread(null); setDraft(null); setMail(await integrationsApi<Mail[]>("inbox", provider, undefined, undefined, { q })); });
        }}>
          <label className="grow text-sm">{provider === "google" ? "Search Gmail" : "Search Outlook"}<input className={field} name="q" maxLength={160} placeholder="subject:demo" /></label>
          <button className={button} disabled={busy}>Search messages</button>
        </form>}
        {mail && <ul className="space-y-2 text-sm" aria-label="Provider inbox">
          {mail.length === 0 && <li>No matching messages.</li>}
          {mail.map((item) => <li key={item.id} className="break-words border-b border-border pb-2">
            <strong>{item.subject}</strong><p>{item.sender}</p><p>{item.preview}</p>
            {item.thread_id && <button className={button + " mt-1"} type="button" disabled={busy}
              onClick={() => void perform(async () => { setDraft(null); setThread(await integrationsApi<MailThread>("thread", provider, undefined, item.thread_id!)); })}>Open thread</button>}
          </li>)}
        </ul>}
        {thread && <section className="rounded-lg border p-3" aria-label={provider === "google" ? "Gmail thread" : "Outlook conversation"}>
          <div className="flex justify-between gap-2"><h3 className="font-semibold">{provider === "google" ? "Gmail thread" : "Outlook conversation"}</h3><button className={button} type="button" onClick={() => { setThread(null); setDraft(null); }}>Close thread</button></div>
          <ul className="space-y-3">{thread.messages.map(message => <li className="break-words border-t pt-2 text-sm" key={message.id}>
            <p className="font-medium">{message.subject}</p><p>{message.sender}</p><p className="whitespace-pre-wrap">{message.body}</p>
            <button className={button + " mt-2"} type="button" disabled={busy} onClick={() => void perform(async () =>
              setDraft(await integrationsApi<MailDraft>("thread-draft", provider, {}, thread.id, { message: message.id })))}>Draft reply</button>
          </li>)}</ul>
        </section>}
        {events && <ul className="space-y-2 text-sm" aria-label="Provider calendar">
          {events.length === 0 && <li>No upcoming events.</li>}
          {events.map((item) => <li key={item.id} className="break-words border-b border-border pb-2">
            <strong>{item.title}</strong><p>{item.all_day ? item.starts_at : new Date(item.starts_at).toLocaleString()}</p>
            {item.editable && item.revision && <div className="mt-2 flex gap-2">
              {!item.all_day && <button type="button" className={button} onClick={() => { setAvailable(null); setEdit(item); }}>Edit event</button>}
              <button type="button" className={button} disabled={busy} onClick={() => void perform(() =>
                propose({ action: "cancel_event", event_id: item.id, revision: item.revision }))}>Review cancellation</button>
            </div>}
          </li>)}
        </ul>}
        {item.mail_account && <details open={draft ? true : undefined} className="border-t border-border pt-2"><summary className="cursor-pointer font-medium">{draft ? (provider === "google" ? "Review threaded Gmail draft" : "Review Outlook reply draft") : "Compose live email"}</summary>
          <form key={draft?.reply_message_id ?? "new-mail"} className="mt-2 grid gap-2" onSubmit={email}>
            <label className="text-sm">Recipient<input className={field} name="recipient" required type="email" maxLength={254} defaultValue={draft?.recipient} readOnly={!!draft} /></label>
            <label className="text-sm">Subject<input className={field} name="subject" required maxLength={160} defaultValue={draft?.subject} readOnly={!!draft} /></label>
            <label className="text-sm">Message<textarea className={field} name="body" required maxLength={4000} defaultValue={draft?.body} /></label>
            <div className="flex flex-wrap gap-2"><button className={primary} disabled={busy}>Review email</button>
              {draft && <button type="button" className={button} onClick={() => setDraft(null)}>Discard draft</button>}</div>
          </form>
        </details>}
        {item.calendar_account && <details open={edit ? true : undefined} className="border-t border-border pt-2"><summary className="cursor-pointer font-medium">{edit ? "Edit live event" : "Create live event"}</summary>
          <form key={edit?.id ?? "new"} className="mt-2 grid gap-2" onSubmit={calendar} onChange={() => setAvailable(null)}>
            <label className="text-sm">Event title<input className={field} name="title" defaultValue={edit?.title} required maxLength={160} /></label>
            <label className="text-sm">Starts<input className={field} name="start" required type="datetime-local" defaultValue={edit ? dateField(edit.starts_at) : undefined} /></label>
            <label className="text-sm">Ends<input className={field} name="end" required type="datetime-local" defaultValue={edit ? dateField(edit.ends_at) : undefined} /></label>
            <label className="text-sm">Attendee emails (comma-separated)<input className={field} name="attendees" maxLength={5200} defaultValue={edit?.attendees.join(", ")} /></label>
            {available && <p role="status" className="text-sm">{available}</p>}
            <div className="flex flex-wrap gap-2"><button className={primary} disabled={busy}>Review event</button>
              <button type="button" className={button} disabled={busy} onClick={event => checkAvailability(event.currentTarget.form)}>Check availability</button>
              {edit && <button type="button" className={button} onClick={() => setEdit(null)}>Cancel edit</button>}</div>
          </form>
        </details>}
      </>}
      {provider === "google" && item.drive_account && <section id="google-drive" aria-label="Live Google Drive" className="space-y-2 border-t pt-3">
        <h3 className="font-semibold">Live Google Drive</h3><p className="break-all text-sm">{item.drive_account}</p>
        <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
          event.preventDefault(); void perform(() => findDrive(driveSearch.trim()));
        }}>
          <label className="grow text-sm">File name<input className={field} value={driveSearch} maxLength={160} onChange={event => setDriveSearch(event.target.value)} /></label>
          <button className={button} disabled={busy}>Find files</button>
        </form>
        {drive && <ul className="space-y-2 text-sm" aria-label="Google Drive files">
          {drive.files.length === 0 && <li>No matching files.</li>}
          {drive.files.map(file => <li key={file.id} className="flex flex-wrap items-center gap-2 break-words border-b py-2">
            <span className="min-w-0 grow">{file.name}</span>
            {file.downloadable ? <a className={button} href={"/api/integrations?" + new URLSearchParams({ provider: "google", action: "download", id: file.id })}>Download</a> : <span className="text-muted-foreground">Download unavailable</span>}
          </li>)}
        </ul>}
        {drive?.next_page && <button type="button" className={button} disabled={busy} onClick={() => void perform(() => findDrive(driveSearch.trim(), drive.next_page!))}>Next files</button>}
      </section>}
      {notice && <p role="status" className="text-sm text-accent">{notice}</p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </section>
  );
}

export function IntegrationsWorkspace() {
  const [data, setData] = useState<Connections | null>(null);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<string | null>(null);
  const [oauth, setOAuth] = useState("");
  async function reload() {
    const [items, pending] = await Promise.all([
      integrationsApi<Connections>("list"), integrationsApi<Approval[]>("approvals"),
    ]);
    setData(items); setApprovals(pending);
  }
  useEffect(() => {
    queueMicrotask(() => {
      void reload().catch((error) => setError(errorText(error)));
      setOAuth(new URLSearchParams(window.location.search).get("oauth") ?? "");
    });
  }, []);

  async function act(operation: () => Promise<unknown>) {
    setBusy(true); setError("");
    try { await operation(); } catch (error) { setError(errorText(error)); } finally { setBusy(false); }
  }

  function decide(item: Approval, decision: "approve" | "reject") {
    void act(async () => {
      await integrationsApi("decision", undefined, { decision, fingerprint: item.fingerprint }, item.id);
      setConfirm(null); await reload();
    });
  }

  return (
    <div className="space-y-4">
      {oauth === "failed" && <p role="alert" className="text-sm text-red-700">Authorization failed or was cancelled. Start again with the intended demo account.</p>}
      {oauth === "connected" && <p role="status" className="text-sm text-accent">Authorization completed.</p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {data && <>
        <section className={box} aria-label="Google sign-in">
          <h2 className="font-semibold">Google sign-in</h2>
          <p className="my-2 text-sm text-muted-foreground">{data.google_linked ? "Google sign-in is linked to your local account." : "Link a verified Google account that uses your application email."}</p>
          {data.google_linked ? <button className={button} type="button" disabled={busy} onClick={() => void act(async () => {
            await integrationsApi("unlink", undefined, {}); await reload();
          })}>Remove Google sign-in</button> :
            <button className={button} type="button" disabled={busy || !data.connections.find((item) => item.provider === "google")?.configured}
              onClick={() => void act(() => authorize("google", "link"))}>Link Google sign-in</button>}
        </section>
        <div className="grid gap-3 md:grid-cols-2">
          {data.connections.map((item) => <ProviderPanel key={item.provider} item={item} changed={reload} />)}
        </div>
      </>}
      <section className={box} aria-label="Live approvals">
        <h2 className="font-semibold">Live approvals</h2>
        {!approvals.length && <p className="mt-2 text-sm text-muted-foreground">No live requests to review.</p>}
        <ul className="mt-2 space-y-3">
          {approvals.map((item) => <li key={item.id} className="rounded-lg border border-border p-3 text-sm">
            <p className="font-semibold">{titles[String(item.payload.action)]} · {brands[item.provider]}</p>
            <p className="break-words text-muted-foreground">{item.account} · {item.status === "sent" ? "Accepted by provider" : item.status}</p>
            <dl className="my-2 grid gap-1">{Object.entries(item.payload).filter(([name]) => name !== "action").map(([name, value]) =>
              <div key={name}><dt className="font-medium capitalize">{name.replaceAll("_", " ")}</dt>
                <dd className="whitespace-pre-wrap break-words">{Array.isArray(value) ? value.join(", ") || "None" : value}</dd></div>)}</dl>
            {item.receipt && <p className="mb-2 break-words">{item.receipt}</p>}
            {item.status === "pending" && <div className="flex flex-wrap gap-2">
              {confirm === item.id ? <>
                <p className="w-full">This performs the reviewed operation on the connected account.</p>
                <button className={primary} disabled={busy} type="button" onClick={() => decide(item, "approve")}>Confirm live operation</button>
                <button className={button} disabled={busy} type="button" onClick={() => setConfirm(null)}>Back</button>
              </> : <>
                <button className={primary} disabled={busy} type="button" onClick={() => setConfirm(item.id)}>Approve live request</button>
                <button className={button} disabled={busy} type="button" onClick={() => decide(item, "reject")}>Reject</button>
              </>}
            </div>}
          </li>)}
        </ul>
      </section>
    </div>
  );
}
