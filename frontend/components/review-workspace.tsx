"use client";

import { useEffect, useRef, useState } from "react";

type Capability = {
  key: string; name: string; application: string; purpose: string; status: string;
  granted_at: string | null; revoked_at: string | null;
};
type PermissionRequest = {
  id: string; capability: string; reason: string; status: string; created_at: string;
};
type Item = {
  id: string; ledger: "local" | "live"; operation: string; application: string; account?: string;
  reason: string; consequences: string; parameters: Record<string, unknown>; fingerprint?: string;
  status: string; receipt?: string; created_at: string;
};
type Data = {
  workspace_id: string; can_manage: boolean; permissions: Capability[];
  requests: PermissionRequest[]; actions?: Item[];
};

const button = "rounded-lg border border-border px-3 py-2 text-sm font-medium hover:border-accent disabled:opacity-50";
const panel = "min-w-0 rounded-xl border border-border bg-white p-4";
const field = "w-full rounded-lg border border-border px-2 py-1.5";
const show = (state: string) => state.replaceAll("_", " ");
const date = (value: string) => new Date(value).toLocaleString();
const editable = new Set(["title", "recipient", "subject", "body", "starts_at", "ends_at",
  "attendees", "all_day", "held_at", "series", "visibility", "meeting_visibility"]);

async function request<T>(query: Record<string, string>, payload?: object): Promise<T> {
  const response = await fetch("/api/consent?" + new URLSearchParams(query), {
    cache: "no-store",
    ...(payload === undefined ? {} : {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload),
    }),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Review failed.");
  return result as T;
}

function ActionCard({ item, pending, submit }: {
  item: Item; pending: boolean;
  submit: (key: string, ledger: string, action: string, payload: object) => Promise<void>;
}) {
  const [changes, setChanges] = useState<Record<string, unknown> | null>(null);
  const liveEdit = useRef<{ signature: string; id: string } | null>(null);
  const affected = Object.entries(item.parameters).filter(([key]) =>
    ["recipient", "attendees", "event_id", "task_id", "meeting_id", "document_id"].includes(key));
  const canEdit = !["delete_task", "delete_document", "share_document", "cancel_event"].includes(String(item.parameters.action));
  return (
    <article className={panel + " space-y-3"} aria-label={item.operation}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">{item.operation}</h3>
        <span className="rounded-md bg-[#e5f1eb] px-2 py-1 text-xs font-medium capitalize">{show(item.status)}</span>
      </div>
      <dl className="grid gap-1 text-sm sm:grid-cols-[9rem_1fr]">
        <dt className="text-muted-foreground">Application</dt><dd>{item.application}{item.account && " · " + item.account}</dd>
        <dt className="text-muted-foreground">Requested</dt><dd>{date(item.created_at)}</dd>
        <dt className="text-muted-foreground">Reason</dt><dd>{item.reason}</dd>
        <dt className="text-muted-foreground">Consequence</dt><dd>{item.consequences}</dd>
        <dt className="text-muted-foreground">Recipients or resources</dt>
        <dd className="break-all">{affected.length ? affected.map(([key, value]) => show(key) + " " + (Array.isArray(value) ? value.join(", ") || "None" : String(value))).join(" · ") : item.application}</dd>
      </dl>
      <details open={item.status === "pending" ? true : undefined}>
        <summary className="cursor-pointer text-sm font-medium">Exact action parameters</summary>
        <pre className="mt-2 whitespace-pre-wrap break-all rounded-lg bg-muted p-3 text-xs">{JSON.stringify(item.parameters, null, 2)}</pre>
      </details>
      {item.receipt && <p className="text-sm" role="status">Receipt · {item.receipt}</p>}
      {item.status === "pending" && (
        changes ? <form className="space-y-2" onSubmit={(event) => {
          event.preventDefault();
          if (item.ledger === "local") {
            void submit(item.id, item.ledger, "edit", changes);
            return;
          }
          const signature = JSON.stringify(changes);
          if (liveEdit.current?.signature !== signature) {
            liveEdit.current = { signature, id: crypto.randomUUID() };
          }
          void submit(item.id, item.ledger, "edit", { request_id: liveEdit.current.id, payload: changes });
        }}>
          {Object.entries(changes).filter(([key]) => editable.has(key)).map(([key, value]) => (
            <label className="block text-sm capitalize" key={key}>{show(key)}
              {typeof value === "boolean"
                ? <input className="ml-2" type="checkbox" checked={value}
                    onChange={(event) => setChanges({ ...changes, [key]: event.target.checked })} />
                : <textarea className={field} defaultValue={Array.isArray(value) ? value.join("\n") : String(value ?? "")}
                    rows={key === "body" ? 4 : 1}
                    onChange={(event) => setChanges({ ...changes, [key]: Array.isArray(value)
                      ? event.target.value.split("\n").map((line) => line.trim()).filter(Boolean)
                      : event.target.value || (key === "series" ? null : "") })} />}
            </label>
          ))}
          <button className={button} disabled={pending}>Save new version</button>{" "}
          <button className={button} type="button" onClick={() => setChanges(null)}>Cancel edit</button>
        </form> : <div className="flex flex-wrap gap-2">
          {(["approve", "reject"] as const).map((decision) => <button key={decision} type="button"
            className={button + " capitalize"} disabled={pending} onClick={() => void submit(
              item.id, item.ledger, "decision", item.fingerprint ? { decision, fingerprint: item.fingerprint } : { decision },
            )}>{decision}</button>)}
          {canEdit && Object.keys(item.parameters).some((key) => editable.has(key)) && <button type="button" className={button}
            disabled={pending} onClick={() => setChanges(item.parameters)}>Edit proposal</button>}
        </div>
      )}
    </article>
  );
}

export function ReviewWorkspace({ onlyPermissions = false }: { onlyPermissions?: boolean }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [filter, setFilter] = useState("all");
  const view = onlyPermissions ? "permissions" : "centre";
  useEffect(() => {
    let active = true;
    void request<Data>({ view }).then((result) => {
      if (active) setData(result);
    }).catch((failure) => {
      if (active) setError(failure.message);
    });
    return () => { active = false; };
  }, [view]);

  async function submit(key: string, ledger: string, action: string, payload: object) {
    setPending(true);
    setError("");
    try {
      await request({ key, ledger, action }, payload);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Review failed.");
    }
    try { setData(await request<Data>({ view })); }
    catch { setError("The review list could not be refreshed."); }
    finally { setPending(false); }
  }

  function permission(key: string, decision: string, requestId?: string) {
    void submit(key, "permission", "", { decision, request_id: requestId, workspace_id: data?.workspace_id });
  }

  return (
    <div className="space-y-6">
      {error && <p className="text-sm text-red-700" role="alert">{error}</p>}
      {!data && !error && <p role="status">Loading reviews…</p>}
      {data && <>
        {onlyPermissions && <section aria-label="Capabilities" className="grid gap-3 sm:grid-cols-2">
          {data.permissions.map((item) => (
            <article className={panel + " space-y-2 text-sm"} key={item.key} aria-label={item.name}>
              <h2 className="text-base font-semibold">{item.name}</h2>
              <p>{item.application} · <span className="capitalize">{show(item.status)}</span></p>
              <p className="text-muted-foreground">{item.purpose}</p>
              {item.granted_at && <p>Last granted · {date(item.granted_at)}</p>}
              {item.revoked_at && <p>Last revoked · {date(item.revoked_at)}</p>}
              {data.can_manage && (item.status === "granted"
                ? <button className={button} disabled={pending} onClick={() => permission(item.key, "revoke")}>Revoke</button>
                : <div className="flex gap-2">
                  <button className={button} disabled={pending} onClick={() => permission(item.key, "grant")}>Grant</button>
                  <button className={button} disabled={pending} onClick={() => permission(item.key, "deny")}>Deny</button>
                </div>)}
            </article>
          ))}
        </section>}
        <section aria-labelledby="permission-requests" className="space-y-2">
          <h2 id="permission-requests" className="text-xl font-semibold">Permission requests</h2>
          {data.requests.length === 0 && <p className="text-sm text-muted-foreground">No permission requests.</p>}
          {data.requests.map((item) => (
            <article className={panel + " space-y-2 text-sm"} key={item.id} aria-label={"Permission request " + item.capability}>
              <h3 className="font-semibold">{data.permissions.find(({ key }) => key === item.capability)?.name}</h3>
              <p>{item.reason}</p><p className="capitalize">{show(item.status)} · {date(item.created_at)}</p>
              {data.can_manage && item.status === "pending" && <div className="flex gap-2">
                <button className={button} disabled={pending} onClick={() => permission(item.capability, "grant", item.id)}>Grant request</button>
                <button className={button} disabled={pending} onClick={() => permission(item.capability, "deny", item.id)}>Deny request</button>
              </div>}
            </article>
          ))}
        </section>
        {data.actions && <section aria-labelledby="action-requests" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="action-requests" className="text-xl font-semibold">Action approvals</h2>
            <label className="text-sm">Status <select className={button + " capitalize"} value={filter} onChange={(event) => setFilter(event.target.value)}>
              {["all", "pending", "approved", "rejected", "expired", "executed", "failed", "superseded", "unknown"].map((state) =>
                <option key={state}>{state}</option>)}
            </select></label>
          </div>
          {data.actions.filter((item) => filter === "all" || (item.status === filter || filter === "approved" && item.status === "executed")).map((item) =>
            <ActionCard key={item.id} item={item} pending={pending} submit={submit} />)}
          {!data.actions.some((item) => filter === "all" || (item.status === filter || filter === "approved" && item.status === "executed")) && <p className="text-sm text-muted-foreground">No matching action approvals.</p>}
        </section>}
      </>}
    </div>
  );
}
