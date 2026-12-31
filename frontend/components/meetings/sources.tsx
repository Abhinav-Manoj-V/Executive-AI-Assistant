"use client";

import Link from "next/link";
import { FileText, Upload } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { MeetingRecording } from "@/components/meetings/recording";
import { button, input, panel, primary } from "@/components/meetings/meeting-form";
import { explain, meetingApi, type MeetingAction, type Source } from "@/lib/meetings";

const sourceNames = { audio: "Audio recording", notes: "Meeting notes", transcript: "Transcript upload" };
const states = { queued: "Waiting for worker", processing: "Processing locally", ready: "Ready for review", failed: "Processing failed" };
const audioTypes: Record<string, string> = { wav: "audio/wav", webm: "audio/webm", ogg: "audio/ogg", mp4: "audio/mp4", m4a: "audio/mp4", mp3: "audio/mpeg" };

export function SourceUpload({ meeting, refreshed }: { meeting: string; refreshed: () => void }) {
  const [kind, setKind] = useState<Source["kind"]>("transcript");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const consentId = useId();

  async function upload(blob: Blob, sourceKind: Source["kind"]) {
    setBusy(true);
    setStatus("");
    setError("");
    try {
      await meetingApi({ meeting, kind: sourceKind, consent: String(consent) }, blob);
      setStatus("Source saved. Processing runs in the background.");
      refreshed();
      return true;
    } catch (error) {
      setError(explain(error));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function uploadFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get("source");
    if (!(file instanceof File) || !file.size) return;
    const extension = file.name.toLowerCase().split(".").pop() ?? "";
    const type = kind === "audio" ? audioTypes[extension] : extension === "txt" ? "text/plain" : undefined;
    if (!type) {
      setError("Choose a supported audio file or a .txt file for a transcript or notes.");
      return;
    }
    if (file.size > (kind === "audio" ? 24 * 1024 * 1024 : 256 * 1024)) {
      setError("The file exceeds the upload limit.");
      return;
    }
    if (await upload(file.slice(0, file.size, type), kind)) form.reset();
  }

  return (
    <section className={panel + " space-y-3"} aria-label="Meeting sources">
      <h3 className="font-semibold">Add a meeting source</h3>
      <form className="grid items-end gap-3 sm:grid-cols-[10rem_minmax(0,1fr)_auto]" onSubmit={(event) => void uploadFile(event)}>
        <label className="text-sm font-medium">Source type
          <select className={input} value={kind} disabled={busy} onChange={(event) => setKind(event.target.value as Source["kind"])}>
            <option value="transcript">Transcript</option><option value="notes">Notes</option><option value="audio">Audio</option>
          </select>
        </label>
        <label className="min-w-0 text-sm font-medium">Source file
          <input key={kind} name="source" className={input} type="file" accept={kind === "audio" ? ".wav,.webm,.ogg,.m4a,.mp4,.mp3" : ".txt"} required disabled={busy} />
        </label>
        <button className={primary} disabled={busy || (kind === "audio" && !consent)}><Upload size={16} aria-hidden /> Upload source</button>
      </form>
      <label htmlFor={consentId} className="flex items-start gap-2 text-sm text-muted-foreground">
        <input type="checkbox" id={consentId} checked={consent} disabled={busy} onChange={(event) => setConsent(event.target.checked)} className="mt-1 accent-[#245a4d]" />
        All participants consented to recording and storing the meeting audio.
      </label>
      <MeetingRecording key={String(consent)} consent={consent} upload={(clip) => upload(clip, "audio")} />
      <p className="text-xs text-muted-foreground">Audio up to 20 minutes and 24 MiB. Notes and transcripts use UTF-8 text up to 256 KiB.</p>
      {status && <p role="status" className="text-sm text-accent">{status}</p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </section>
  );
}

function EvidenceLink({ source, line }: { source: string; line: number }) {
  return <a className="text-xs font-medium text-accent underline" href={"#source-" + source + "-" + line}>Source line {line}</a>;
}

function ActionReview({ source, meeting, item, canEdit, refreshed }: {
  source: string; meeting: string; item: MeetingAction; canEdit: boolean; refreshed: () => void;
}) {
  const [reviewing, setReviewing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const id = useId();

  async function review(decision: object) {
    setBusy(true);
    setError("");
    try {
      await meetingApi({ meeting, action: item.id }, decision);
      setReviewing(false);
      refreshed();
    } catch (error) {
      setError(explain(error));
    } finally {
      setBusy(false);
    }
  }

  function approve(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const due = String(data.get("due_at") || "");
    const reminder = String(data.get("remind_at") || "");
    void review({
      decision: "approve", title: String(data.get("title")), due_at: due ? new Date(due).toISOString() : null,
      remind_at: reminder ? new Date(reminder).toISOString() : null,
    });
  }

  return (
    <li className="rounded-xl border border-border p-3">
      <p className="break-words text-sm font-medium">{item.title}</p>
      <p className="mt-1 text-xs text-muted-foreground">
        {item.explicit_owner && <span className="mr-3">Owner in source · {item.explicit_owner}</span>}
        {item.explicit_due && <span className="mr-3">Deadline in source · {item.explicit_due}</span>}
        <EvidenceLink source={source} line={item.line} />
      </p>
      {item.status === "converted" && (
        <p className="mt-2 text-sm text-accent">
          {item.task_id
            ? <Link href="/productivity?view=tasks" className="underline">{item.task_status === "completed" ? "Task completed" : "Task created"}{item.reminder_id ? " with reminder" : ""}</Link>
            : canEdit ? "Task was removed" : "Converted to a task"}
        </p>
      )}
      {item.status === "rejected" && <p className="mt-2 text-sm text-muted-foreground">Dismissed</p>}
      {item.status === "pending" && !canEdit && <p className="mt-2 text-sm text-muted-foreground">Awaiting owner review</p>}
      {item.status === "pending" && canEdit && !reviewing && (
        <div className="mt-2 flex flex-wrap gap-2">
          <button type="button" className={button} disabled={busy} onClick={() => setReviewing(true)}>Review action</button>
          <button type="button" className={button} disabled={busy} onClick={() => void review({ decision: "reject" })}>Dismiss</button>
        </div>
      )}
      {item.status === "pending" && reviewing && (
        <form className="mt-3 grid gap-3 border-t border-border pt-3" onSubmit={approve}>
          <label className="text-sm font-medium" htmlFor={id}>Task title
            <input id={id} name="title" className={input} defaultValue={item.title} maxLength={160} required />
          </label>
          <p className="text-xs text-muted-foreground">The task goes to your personal task list. Confirm any date and time before creating a reminder.</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm font-medium">Task deadline<input name="due_at" className={input} type="datetime-local" /></label>
            <label className="text-sm font-medium">Reminder time<input name="remind_at" className={input} type="datetime-local" /></label>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className={primary} disabled={busy}>Approve and create task</button>
            <button type="button" className={button} disabled={busy} onClick={() => setReviewing(false)}>Cancel review</button>
          </div>
        </form>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>}
    </li>
  );
}

export function SourceReview({ source, meeting, canEdit, refreshed }: {
  source: Source; meeting: string; canEdit: boolean; refreshed: () => void;
}) {
  const [error, setError] = useState("");
  const [retrying, setRetrying] = useState(false);

  async function retry() {
    setRetrying(true);
    setError("");
    try {
      await meetingApi({ meeting, source: source.id }, {});
      refreshed();
    } catch (error) {
      setError(explain(error));
    } finally {
      setRetrying(false);
    }
  }

  return (
    <article className={panel + " space-y-4"}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="inline-flex items-center gap-2 font-semibold"><FileText size={17} aria-hidden /> {sourceNames[source.kind]}</h3>
        <p className="text-sm text-muted-foreground">{states[source.state]}</p>
      </div>
      {source.consent_at && <p className="text-xs text-muted-foreground">Recording consent confirmed {new Date(source.consent_at).toLocaleString()}.</p>}
      {source.state === "failed" && <p className="text-sm text-red-700">{source.error}</p>}
      {source.state === "failed" && canEdit && <button type="button" className={button} disabled={retrying} onClick={() => void retry()}>Retry processing</button>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {source.lines && source.summary && (
        <>
          <div className="grid gap-3 md:grid-cols-3">
            {([["Summary", source.summary.overview], ["Key discussions", source.summary.discussions], ["Decisions", source.summary.decisions]] as const).map(([label, lines]) => (
              <section key={label} className="rounded-xl bg-[#f2f7f4] p-3">
                <h4 className="text-sm font-semibold">{label}</h4>
                {lines.length ? <ul className="mt-2 space-y-2 text-sm">{lines.map((line) => (
                  <li key={line} className="break-words">{source.lines?.[line - 1]?.text} <EvidenceLink source={source.id} line={line} /></li>
                ))}</ul> : <p className="mt-2 text-sm text-muted-foreground">None identified.</p>}
              </section>
            ))}
          </div>
          <section>
            <h4 className="text-sm font-semibold">Action items</h4>
            {source.actions.length ? <ul className="mt-2 grid gap-2">{source.actions.map((item) => (
              <ActionReview key={item.id} source={source.id} meeting={meeting} item={item} canEdit={canEdit} refreshed={refreshed} />
            ))}</ul> : <p className="mt-1 text-sm text-muted-foreground">No explicit actions identified.</p>}
          </section>
          <details open className="rounded-xl border border-border p-3">
            <summary className="cursor-pointer text-sm font-semibold">Source text{source.language && " · " + source.language}</summary>
            <ol className="mt-2 list-decimal space-y-2 pl-6 text-sm text-muted-foreground">
              {source.lines.map((line, index) => (
                <li className="scroll-mt-4 break-words rounded target:bg-[#dcefe5]" id={"source-" + source.id + "-" + (index + 1)} key={index}>
                  {line.start_seconds != null && <time className="mr-2 font-mono text-xs">{line.start_seconds.toFixed(1)}s</time>}{line.text}
                </li>
              ))}
            </ol>
          </details>
        </>
      )}
    </article>
  );
}
