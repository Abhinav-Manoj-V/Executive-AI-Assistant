"use client";

import Link from "next/link";
import { BookOpen, FilePlus2, Link2, Search, Upload } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { CitationList } from "@/components/knowledge/citations";
import { errorMessage, knowledgeApi, labels, type Answer, type DocumentCard, type SourceOption } from "@/lib/knowledge";

const panel = "min-w-0 rounded-2xl border border-border bg-white p-4 sm:p-5";
const button = "inline-flex items-center justify-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium hover:border-accent disabled:opacity-50";
const primary = "inline-flex items-center justify-center gap-2 rounded-lg bg-accent px-3 py-2 text-sm font-medium text-white hover:bg-[#0f554c] disabled:opacity-50";
const field = "mt-1 w-full rounded-lg border border-border bg-white px-3 py-2 text-sm";
const types: Record<string, { kind: string; mime: string }> = {
  pdf: { kind: "pdf", mime: "application/pdf" },
  txt: { kind: "text", mime: "text/plain" },
  docx: { kind: "docx", mime: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" },
};
const states = { queued: "Queued", indexing: "Indexing", ready: "Indexed", failed: "Index failed" };

function SourceForms({ changed }: { changed: () => void }) {
  const [options, setOptions] = useState<SourceOption[]>([]);
  const [selected, setSelected] = useState("");
  const [sourceVisibility, setSourceVisibility] = useState("private");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loaded, setLoaded] = useState(false);
  const origin = options.find((item) => item.kind + ":" + item.id === selected);

  async function loadOptions() {
    if (loaded) return;
    setError("");
    try {
      setOptions(await knowledgeApi<SourceOption[]>("sources"));
      setLoaded(true);
    } catch (error) {
      setError(errorMessage(error));
    }
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const file = fields.get("file");
    if (!(file instanceof File) || file.size === 0) return;
    setError("");
    setMessage("");
    const type = types[file.name.toLowerCase().split(".").pop() || ""];
    if (!type || file.size > 8 * 1024 * 1024) {
      setError("Choose a PDF, UTF-8 text or DOCX file no larger than 8 MiB.");
      return;
    }
    setBusy(true);
    try {
      await knowledgeApi("upload", { kind: type.kind, name: file.name, visibility: String(fields.get("visibility")) },
        file.slice(0, file.size, type.mime));
      setMessage("Document added. Indexing runs in the background.");
      form.reset();
      changed();
    } catch (error) {
      setError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  async function importSource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!origin) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await knowledgeApi("import", {}, {
        kind: origin.kind, source_id: origin.id, visibility: origin.workspace_shareable ? sourceVisibility : "private",
      });
      setMessage("Source added. Indexing runs in the background.");
      setSelected("");
      setSourceVisibility("private");
      changed();
    } catch (error) {
      setError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={panel + " grid gap-4"} aria-label="Add knowledge">
      <details open>
        <summary className="cursor-pointer font-semibold"><FilePlus2 size={16} aria-hidden className="mr-1 inline" /> Upload document</summary>
        <form className="mt-3 grid gap-3" onSubmit={(event) => void upload(event)}>
          <label className="min-w-0 text-sm font-medium">Document file
            <input className={field} type="file" name="file" accept=".txt,.pdf,.docx" required disabled={busy} />
          </label>
          <label className="text-sm font-medium">Document visibility
            <select className={field} name="visibility" defaultValue="private" disabled={busy}>
              <option value="private">Private</option><option value="workspace">Workspace members</option>
            </select>
          </label>
          <button className={primary + " justify-self-start"} disabled={busy}><Upload size={16} aria-hidden /> Upload document</button>
        </form>
      </details>
      <details className="border-t border-border pt-3" onToggle={(event) => { if (event.currentTarget.open) void loadOptions(); }}>
        <summary className="cursor-pointer font-semibold"><Link2 size={16} aria-hidden className="mr-1 inline" /> Import existing source</summary>
        <form className="mt-3 grid gap-3" onSubmit={(event) => void importSource(event)}>
          <label className="text-sm font-medium">Workspace source
            <select className={field} value={selected} onChange={(event) => {
              setSelected(event.target.value); setSourceVisibility("private");
            }} required disabled={busy}>
              <option value="">{loaded && !options.length ? "No sources available" : "Choose a source"}</option>
              {options.map((item) => <option key={item.kind + ":" + item.id} value={item.kind + ":" + item.id}>{labels[item.kind]} · {item.title}</option>)}
            </select>
          </label>
          {origin?.workspace_shareable && <label className="text-sm font-medium">Source visibility
            <select className={field} value={sourceVisibility} onChange={(event) => setSourceVisibility(event.target.value)}>
              <option value="private">Private</option><option value="workspace">Workspace members</option>
            </select>
          </label>}
          <button className={button + " justify-self-start"} disabled={busy || !selected}>Import source</button>
        </form>
      </details>
      {message && <p role="status" className="text-sm text-accent">{message}</p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </section>
  );
}

function Library({ rows, refresh, error, ready, changed }: {
  rows: DocumentCard[]; refresh: () => void; error: string; ready: boolean; changed: () => void;
}) {
  const [confirm, setConfirm] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [mutationError, setMutationError] = useState("");
  const [proposed, setProposed] = useState(false);

  async function mutate(item: DocumentCard, action: "reindex" | "delete" | "share") {
    setBusy(item.id);
    setMutationError("");
    try {
      await knowledgeApi(action, { document: item.id }, { revision: item.revision });
      setConfirm(null);
      if (action === "reindex") changed();
      else setProposed(true);
    } catch (error) {
      setMutationError(errorMessage(error));
      refresh();
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className={panel} aria-label="Your documents">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">Your documents</h2>
        <button className={button} type="button" onClick={refresh}>Refresh</button>
      </div>
      {error && <p className="mt-2 text-sm text-red-700" role="alert">{error}</p>}
      {mutationError && <p className="mt-2 text-sm text-red-700" role="alert">{mutationError}</p>}
      {proposed && <p role="status" className="mt-2 text-sm">Request submitted. <Link href="/approval-centre" className="text-accent underline">Open Approval Centre</Link></p>}
      {!ready && <p className="mt-2 text-sm text-muted-foreground">Loading documents…</p>}
      {ready && !error && rows.length === 0 && <p className="mt-2 text-sm text-muted-foreground">Upload or import a source to start your library.</p>}
      <ul className="mt-3 grid gap-2">
        {rows.map((item) => (
          <li className="rounded-xl border border-border p-3" key={item.id}>
            <p className="break-words text-sm font-semibold">{item.title}</p>
            <p className="mt-1 text-xs text-muted-foreground">{labels[item.kind]} · {item.visibility === "private" ? "Private" : "Workspace"} · {states[item.state]}</p>
            {item.error && <p className="mt-2 text-xs text-red-700">{item.error}</p>}
            {confirm === item.id ? (
              <div className="mt-2 flex flex-wrap gap-2">
                <p className="w-full text-xs text-red-700">This removes the indexed copy and its citations.</p>
                <button type="button" className={button + " text-red-700"} disabled={busy === item.id} onClick={() => void mutate(item, "delete")}>Delete document</button>
                <button type="button" className={button} disabled={busy === item.id} onClick={() => setConfirm(null)}>Cancel</button>
              </div>
            ) : (
              <div className="mt-2 flex flex-wrap gap-2">
                {["ready", "failed"].includes(item.state) && <button type="button" className={button} disabled={busy === item.id} onClick={() => void mutate(item, "reindex")}>Re-index</button>}
                {item.visibility === "private" && item.state === "ready" && <button type="button" className={button} disabled={busy === item.id} onClick={() => void mutate(item, "share")}>Request sharing</button>}
                <button type="button" className={button} disabled={busy === item.id} onClick={() => setConfirm(item.id)}>Remove</button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function KnowledgeWorkspace() {
  const [rows, setRows] = useState<DocumentCard[]>([]);
  const [listError, setListError] = useState("");
  const [queryError, setQueryError] = useState("");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const pending = rows.some((row) => row.state === "queued" || row.state === "indexing");

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const data = await knowledgeApi<DocumentCard[]>("list");
        if (!ignore) { setRows(data); setReady(true); setListError(""); }
      } catch (error) {
        if (!ignore) { setListError(errorMessage(error)); setReady(true); }
      }
    }
    void load();
    const timer = pending ? window.setInterval(() => void load(), 2200) : undefined;
    return () => { ignore = true; if (timer) window.clearInterval(timer); };
  }, [refresh, pending]);

  function reload() {
    setRefresh((value) => value + 1);
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setAnswer(null);
    setQueryError("");
    try {
      setAnswer(await knowledgeApi<Answer>("search", {}, { question: question.trim() }));
    } catch (error) {
      setQueryError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="mb-5">
        <h1 className="text-3xl font-semibold tracking-tight">Knowledge</h1>
        <p className="mt-1 text-sm text-muted-foreground">Search permitted sources and open the evidence behind each answer.</p>
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(17rem,22rem)_minmax(0,1fr)]">
        <aside className="grid gap-4 lg:order-1">
          <SourceForms changed={reload} />
          <Library rows={rows} ready={ready} error={listError} refresh={reload} changed={() => { reload(); setAnswer(null); }} />
        </aside>
        <section className={panel + " lg:order-2"} aria-label="Ask Knowledge">
          <h2 className="inline-flex items-center gap-2 text-lg font-semibold"><BookOpen size={19} aria-hidden /> Ask Knowledge</h2>
          <form className="mt-4 grid gap-3" onSubmit={(event) => void ask(event)}>
            <label className="text-sm font-medium">Question
              <textarea className={field} rows={3} value={question} onChange={(event) => setQuestion(event.target.value)} required minLength={3} maxLength={500} />
            </label>
            <button className={primary + " justify-self-start"} disabled={busy || question.trim().length < 3}><Search size={16} aria-hidden /> Search sources</button>
          </form>
          {busy && <p role="status" className="mt-4 text-sm text-muted-foreground">Searching local sources…</p>}
          {queryError && <p role="alert" className="mt-4 text-sm text-red-700">{queryError}</p>}
          {answer && (
            <div aria-live="polite" className="mt-5 border-t border-border pt-4">
              <p className="text-sm font-semibold">{answer.message}</p>
              {answer.mode !== "no_evidence" && <p className="mt-1 text-xs text-muted-foreground">{answer.mode === "ollama" ? "Local model-selected excerpts" : "Local extractive answer"}</p>}
              <CitationList citations={answer.citations} />
            </div>
          )}
        </section>
      </div>
    </>
  );
}
