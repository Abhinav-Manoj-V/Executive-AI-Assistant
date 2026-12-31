"use client";

import { useState } from "react";

import { MailEditor, button, field, formValues, panel, secondary, useResource } from "@/components/productivity/forms";
import { type Action, type EmailDraft, type Mail, type MailDetail, displayTime, productivityApi } from "@/lib/productivity";

export type Run = (work: () => Promise<unknown>, success?: string) => Promise<void>;

export function MailPanel({ zone, version, busy, run, propose }: {
  zone: string; version: number; busy: boolean; run: Run; propose: (action: Action) => void;
}) {
  const [folder, setFolder] = useState<"inbox" | "sent">("inbox");
  const [query, setQuery] = useState("");
  const [important, setImportant] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [draft, setDraft] = useState<EmailDraft | null>(null);
  const { data, error } = useResource<Mail[]>("mail", { folder, query, important: String(important && folder === "inbox") }, version);

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(20rem,1fr)_minmax(0,1.5fr)]">
      <section aria-label="Mailbox" className={panel}>
        <div className="flex flex-wrap justify-between gap-2">
          <div className="flex gap-2">
            {(["inbox", "sent"] as const).map((option) => (
              <button type="button" key={option} aria-pressed={folder === option} className={folder === option ? button : secondary} onClick={() => {
                setFolder(option); setSelected(null); setDraft(null);
              }}>{option === "inbox" ? "Inbox" : "Sent"}</button>
            ))}
          </div>
          <button type="button" className={secondary} onClick={() => setDraft({ action: "send_email", recipient: "", subject: "", body: "", reply_to_id: null })}>Compose</button>
        </div>
        <form className="mt-4 flex gap-2" onSubmit={(event) => {
          setQuery(String(formValues(event).get("query"))); setSelected(null);
        }}>
          <input className={field} aria-label="Search email" name="query" placeholder="Search email" maxLength={160} />
          <button className={secondary}>Search</button>
        </form>
        {folder === "inbox" && <label className="mt-3 flex items-center gap-2 text-sm"><input type="checkbox" checked={important} onChange={(e) => { setImportant(e.target.checked); setSelected(null); }} /> Important only</label>}
        {error && <p className="mt-3 text-sm text-red-700" role="alert">{error}</p>}
        {data?.length === 0 && <p className="mt-4 text-sm text-muted-foreground">No matching messages.</p>}
        {data && <ul className="mt-3 divide-y divide-border">
          {data.map((mail) => (
            <li key={mail.id}>
              <button type="button" aria-pressed={selected === mail.id} onClick={() => { setSelected(mail.id); setDraft(null); }} className="w-full rounded-lg px-2 py-3 text-left hover:bg-[#edf5f0]">
                <span className="block font-semibold">{mail.subject}</span>
                <span className="text-sm text-muted-foreground">{folder === "inbox" ? mail.sender : mail.recipient} · {displayTime(mail.created_at, zone)}</span>
                {mail.important && <span className="ml-2 text-xs font-semibold text-accent">Important</span>}
              </button>
            </li>
          ))}
        </ul>}
      </section>
      <section className={panel} aria-label="Email detail">
        {draft ? (
          <>
            <div className="mb-3 flex justify-between"><h2 className="font-semibold">Email draft</h2><button type="button" className={secondary} onClick={() => setDraft(null)}>Close draft</button></div>
            <MailEditor key={draft.reply_to_id ?? "new"} value={draft} busy={busy} save={propose} />
          </>
        ) : selected ? <MessageDetail key={selected} zone={zone} id={selected} run={run} onReply={setDraft} /> :
          <p className="text-sm text-muted-foreground">Select a message to read its summary and thread.</p>}
      </section>
    </div>
  );
}

function MessageDetail({ id, zone, run, onReply }: { id: string; zone: string; run: Run; onReply: (draft: EmailDraft) => void }) {
  const { data, error } = useResource<MailDetail>("mail", { id }, 0);
  if (error) return <p role="alert" className="text-sm text-red-700">{error}</p>;
  if (!data) return <p role="status" className="text-sm text-muted-foreground">Loading email…</p>;
  return (
    <>
      <h2 className="text-lg font-semibold">{data.subject}</h2>
      <p className="mt-1 text-sm text-muted-foreground">{data.sender}</p>
      <p className="mt-4 rounded-lg bg-[#edf5f0] p-3 text-sm"><strong>Summary</strong> · {data.summary}</p>
      <p className="my-4 whitespace-pre-wrap text-sm">{data.body}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={button} onClick={() => onReply({
          action: "send_email", recipient: data.direction === "inbox" ? data.sender : data.recipient,
          subject: (/^re:/i.test(data.subject) ? data.subject : "Re: " + data.subject).slice(0, 160),
          reply_to_id: data.id, body: "Hello,\n\nThank you for your message.\n\nBest regards,",
        })}>Draft reply</button>
        <button type="button" className={secondary} onClick={() => void run(
          () => productivityApi("tasks", {}, { title: ("Follow up: " + data.subject).slice(0,160), email_id: data.id }),
          "Follow-up task saved.",
        )}>Create follow-up task</button>
      </div>
      <details className="mt-5 border-t border-border pt-3">
        <summary className="cursor-pointer text-sm font-semibold">Thread ({data.thread.length})</summary>
        {data.thread.map((item) => (
          <div key={item.id} className="mt-3 rounded-lg bg-[#f5f8f7] p-3 text-sm">
            <p className="font-medium">{item.subject}</p>
            <p className="text-muted-foreground">{item.sender} · {displayTime(item.created_at, zone)}</p>
            <p className="mt-2 whitespace-pre-wrap">{item.body}</p>
          </div>
        ))}
      </details>
    </>
  );
}
