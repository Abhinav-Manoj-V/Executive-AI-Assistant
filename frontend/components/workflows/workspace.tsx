"use client";

import { Bell, Play, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { CitationList } from "@/components/knowledge/citations";
import { kinds, sources, states, workflowApi, workflowError, type Kind, type Notification, type Options, type Run, type RunDetail, type Source } from "@/lib/workflows";

const panel = "min-w-0 rounded-2xl border border-border bg-white p-4 sm:p-5";
const field = "mt-1 w-full rounded-lg border border-border bg-white px-3 py-2 text-sm";
const button = "inline-flex items-center justify-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium hover:border-accent disabled:opacity-50";
const primary = "inline-flex items-center justify-center gap-2 rounded-lg bg-accent px-3 py-2 text-sm font-medium text-white hover:bg-[#0f554c] disabled:opacity-50";
const stepLabels: Record<string, string> = {
  source: "Transcription and extraction", review: "Review actions", draft: "Prepare follow-up draft",
  index: "Index meeting summary", briefing: "Prepare briefing", notifications: "Check notifications", execution: "Execute workflow",
};

function RunControls({ started, date }: { started: (row: Run) => void; date: Intl.DateTimeFormat }) {
  const [kind, setKind] = useState<Kind>("daily");
  const [provider, setProvider] = useState<Source>("mock");
  const [target, setTarget] = useState("");
  const [options, setOptions] = useState<Options | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    void workflowApi<Options>("options").then(value => {
      if (active) setOptions(value);
    }).catch(error => { if (active) setError(workflowError(error)); });
    return () => { active = false; };
  }, []);

  async function change(value: Kind) {
    setKind(value);
    setTarget("");
    setError("");
    if (value === "prep" || value === "post") {
      try {
        setOptions(await workflowApi<Options>("options"));
      } catch (error) {
        setError(workflowError(error));
      }
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const row = await workflowApi<Run>("run", undefined, { kind, provider, target_id: target || null });
      started(row);
    } catch (error) {
      setError(workflowError(error));
    } finally {
      setBusy(false);
    }
  }

  const scoped = kind === "post" || (kind === "prep" && provider === "mock");
  const items = kind === "prep" || kind === "post" ? options?.[kind] ?? [] : [];
  return (
    <form className={panel + " grid gap-3"} onSubmit={(event) => void submit(event)}>
      <h2 className="font-semibold">Run a workflow</h2>
      <label className="text-sm font-medium">Workflow
        <select className={field} value={kind} onChange={(event) => void change(event.target.value as Kind)} disabled={busy}>
          {Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      {Boolean(options?.providers.length) && <label className="text-sm font-medium">Data source
        <select className={field} value={provider} disabled={busy}
          onChange={(event) => { setProvider(event.target.value as Source); setTarget(""); }}>
          <option value="mock">Mock</option>
          {options?.providers.map(value => <option key={value} value={value}>{sources[value]}</option>)}
        </select>
      </label>}
      {options && <p className="text-xs text-muted-foreground">Scheduled source · {sources[options.scheduled_provider]}</p>}
      {provider !== "mock" && kind === "prep" && <p className="text-xs text-muted-foreground">Uses your next eligible connected calendar event.</p>}
      {scoped && (
        <label className="text-sm font-medium">{kind === "prep" ? "Calendar event" : "Meeting source"}
          <select className={field} value={target} onChange={(event) => setTarget(event.target.value)} required disabled={busy}>
            <option value="">{options && !items.length ? "No eligible records" : "Choose a record"}</option>
            {items.map((item) => <option key={item.id} value={item.id}>{item.label} · {date.format(new Date(item.at))}</option>)}
          </select>
        </label>
      )}
      <button className={primary + " justify-self-start"} disabled={busy || (scoped && !target)}><Play size={16} aria-hidden /> Run now</button>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </form>
  );
}

function DraftReview({ row, refresh }: { row: RunDetail; refresh: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const draft = row.result.draft;
  if (!draft) return null;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    const data = Object.fromEntries(new FormData(event.currentTarget));
    try {
      await workflowApi("draft-approval", row.id, data);
      refresh();
    } catch (error) {
      setError(workflowError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mt-4 rounded-xl border border-border p-3" aria-label="Follow-up email draft">
      <h3 className="text-sm font-semibold">Follow-up email draft</h3>
      {row.approval_id ? (
        <Link href={row.provider === "mock" ? "/productivity?view=approvals" : "/approval-centre"} className="mt-2 inline-block text-sm font-medium text-accent underline">Open email approval</Link>
      ) : (
        <form className="mt-2 grid gap-2" onSubmit={(event) => void submit(event)}>
          <label className="text-sm font-medium">Recipient<input name="recipient" type="email" className={field} required maxLength={254} /></label>
          <label className="text-sm font-medium">Subject<input name="subject" className={field} required maxLength={160} defaultValue={draft.subject} /></label>
          <label className="text-sm font-medium">Draft body<textarea name="body" className={field} required maxLength={4000} rows={5} defaultValue={draft.body} /></label>
          <button className={primary + " justify-self-start"} disabled={busy}>Request email approval</button>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        </form>
      )}
    </section>
  );
}

function Detail({ row, date, refresh }: { row: RunDetail; date: Intl.DateTimeFormat; refresh: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function resume() {
    setBusy(true);
    setError("");
    try {
      await workflowApi("retry", row.id, {});
      refresh();
    } catch (error) {
      setError(workflowError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className={panel}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="break-words text-lg font-semibold">{row.result.title ?? kinds[row.kind]}</h2>
          <p className="mt-1 text-xs text-muted-foreground">{states[row.status]} · {row.trigger === "n8n" ? "n8n schedule" : "Manual run"} · {sources[row.provider]} · {row.attempts} attempts</p>
        </div>
        {row.status !== "completed" && <button type="button" className={button} disabled={busy} onClick={() => void resume()}>
          <RefreshCw size={14} aria-hidden /> {row.status === "failed" ? "Retry run" : "Check progress"}
        </button>}
      </div>
      {row.error && <p className="mt-3 text-sm text-red-700" role="alert">{row.error}</p>}
      {error && <p className="mt-3 text-sm text-red-700" role="alert">{error}</p>}
      {row.steps.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-2" aria-label="Workflow checkpoints">
          {row.steps.map((step) => (
            <li className="rounded-lg bg-[#eef5f0] px-2 py-1 text-xs" key={step.name}>
              {stepLabels[step.name] ?? step.name} · {step.status}
            </li>
          ))}
        </ul>
      )}
      {row.result.meeting_id && (
        <Link href={"/meetings?meeting=" + row.result.meeting_id} className="mt-3 inline-block text-sm font-medium text-accent underline">
          Open meeting review
        </Link>
      )}
      {typeof row.result.delivered === "number" && <p className="mt-3 text-sm">{row.result.delivered} new notifications</p>}
      {typeof row.result.approved === "number" && <p className="mt-3 text-sm">{row.result.approved} reviewed tasks · {row.result.reminders ?? 0} linked reminders</p>}
      {row.result.sections && (
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {row.result.sections.map((section) => (
            <section key={section.label} className="min-w-0 rounded-xl border border-border p-3">
              <h3 className="text-sm font-semibold">{section.label}</h3>
              {!section.items.length && <p className="mt-1 text-sm text-muted-foreground">None found.</p>}
              <ul className="mt-2 space-y-2 text-sm">
                {section.items.map((item, index) => <li key={index} className="break-words">
                  {item.href ? <Link href={item.href} className="text-accent underline">{item.label}</Link> : item.label}
                  {item.detail && <p className="text-xs text-muted-foreground">{item.detail}</p>}
                  {item.at && <time className="text-xs text-muted-foreground" dateTime={item.at}>{date.format(new Date(item.at))}</time>}
                </li>)}
              </ul>
            </section>
          ))}
        </div>
      )}
      {row.citations.length > 0 && <div className="mt-4"><h3 className="text-sm font-semibold">Relevant documents</h3><CitationList citations={row.citations} /></div>}
      <DraftReview key={row.id} row={row} refresh={refresh} />
    </article>
  );
}

export function WorkflowWorkspace({ initial, timezone }: { initial?: string; timezone: string }) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [selected, setSelected] = useState(initial ?? "");
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [error, setError] = useState("");
  const [detailError, setDetailError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const date = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: timezone });

  useEffect(() => {
    let alive = true;
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const [history, activeRun] = await Promise.allSettled([
          Promise.all([workflowApi<Run[]>("list"), workflowApi<Notification[]>("notifications")]),
          selected ? workflowApi<RunDetail>("detail", selected) : Promise.resolve(null),
        ]);
        if (!alive) return;
        if (history.status === "fulfilled") {
          const [rows, alerts] = history.value;
          setRuns(rows); setNotifications(alerts); setError("");
        } else {
          setError(workflowError(history.reason));
        }
        if (activeRun.status === "fulfilled") {
          setDetail(activeRun.value); setDetailError("");
        } else {
          setDetailError(workflowError(activeRun.reason));
        }
      } finally {
        loading = false;
      }
    }
    void load();
    const timer = window.setInterval(() => void load(), 3000);
    return () => { alive = false; window.clearInterval(timer); };
  }, [selected, refresh]);

  function reload() {
    setRefresh((value) => value + 1);
  }

  function select(id: string) {
    setSelected(id);
    setDetailError("");
    const url = new URL(window.location.href);
    url.searchParams.set("run", id);
    window.history.replaceState(null, "", url);
  }

  async function open(item: Notification) {
    try {
      if (!item.read_at) await workflowApi("read", item.id, {});
      if (item.kind === "meeting_review" && item.target_id) select(item.target_id);
      reload();
    } catch (error) {
      setError(workflowError(error));
    }
  }

  return (
    <>
      <div className="mb-5"><h1 className="text-3xl font-semibold tracking-tight">Workflows</h1></div>
      {error && <p className="mb-3 text-sm text-red-700" role="alert">{error}</p>}
      <div className="grid items-start gap-4 lg:grid-cols-[17rem_minmax(0,1fr)]">
        <div className="grid gap-4">
          <RunControls started={(row) => { select(row.id); reload(); }} date={date} />
          <aside className={panel} aria-label="Run history">
            <h2 className="font-semibold">Run history</h2>
            {!runs.length && <p className="mt-2 text-sm text-muted-foreground">No runs yet.</p>}
            <ul className="mt-2 max-h-80 space-y-1 overflow-auto">
              {runs.map((run) => <li key={run.id}>
                <button type="button" aria-pressed={selected === run.id} onClick={() => select(run.id)}
                  className={"w-full rounded-lg px-2 py-2 text-left hover:bg-[#eef5f0] " + (selected === run.id ? "bg-[#e2efe7]" : "")}>
                  <span className="block break-words text-sm font-medium">{run.title ?? kinds[run.kind]}</span>
                  <span className="block text-xs text-muted-foreground">{states[run.status]} · {sources[run.provider]} · {date.format(new Date(run.updated_at))}</span>
                </button>
              </li>)}
            </ul>
          </aside>
        </div>
        <div className="grid min-w-0 gap-4">
          {detailError && <p className={panel + " text-sm text-red-700"} role="alert">{detailError}</p>}
          {!detailError && detail?.id === selected && <Detail key={detail.id} row={detail} date={date} refresh={reload} />}
          {!detailError && selected && detail?.id !== selected && <p className={panel + " text-sm text-muted-foreground"} role="status">Loading run…</p>}
          <section className={panel} aria-label="Notifications">
            <h2 className="inline-flex items-center gap-2 font-semibold"><Bell size={17} aria-hidden /> Notifications</h2>
            {!notifications.length && <p className="mt-2 text-sm text-muted-foreground">No notifications yet.</p>}
            <ul className="mt-2 divide-y divide-border">
              {notifications.map((item) => <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div className="min-w-0">
                  <p className={"break-words text-sm " + (item.read_at ? "" : "font-semibold")}>{item.title}</p>
                  <time className="text-xs text-muted-foreground" dateTime={item.created_at}>{date.format(new Date(item.created_at))}</time>
                </div>
                {(item.kind === "meeting_review" || !item.read_at) && (
                  <button type="button" className={button} onClick={() => void open(item)}>{item.kind === "meeting_review" ? "Open review" : "Mark as read"}</button>
                )}
              </li>)}
            </ul>
          </section>
        </div>
      </div>
    </>
  );
}
