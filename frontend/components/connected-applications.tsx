"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { openProviderConsent, type Provider } from "@/lib/integrations";

type Application = {
  key: string;
  name: string;
  description: string;
  status: "mock" | "live" | "disconnected" | "unavailable";
  connected_email: string | null;
  permissions: string[];
  requested_permissions: string[];
  last_synced_at: string | null;
  expires_at: string | null;
  credential: "valid" | "expired" | "refresh_available" | "unavailable" | "none";
  last_error: string | null;
  can_connect: boolean;
  can_mock: boolean;
  can_disconnect: boolean;
  can_revoke: boolean;
  shared: boolean;
};

type Catalog = { workspace_id: string; applications: Application[] };
type Action = "connect" | "mock" | "disconnect" | "revoke";
const labels = { mock: "Mock", live: "Live connection", disconnected: "Disconnected", unavailable: "Unavailable" };
const credentials = {
  valid: "Valid", expired: "Expired", refresh_available: "Expired · refresh available",
  unavailable: "Unavailable", none: "No credentials",
};
const button = "rounded-lg border border-border px-3 py-2 text-sm font-medium hover:border-accent disabled:opacity-50";

async function catalogRequest(workspaceId: string) {
  const response = await fetch("/api/applications", { cache: "no-store" });
  if (!response.ok) throw new Error("Could not load applications.");
  const catalog = await response.json() as Catalog;
  if (catalog.workspace_id !== workspaceId) throw new Error("The active workspace changed. Reload this page.");
  return catalog.applications;
}

function displayDate(value: string | null, fallback: string) {
  return value ? new Date(value).toLocaleString() : fallback;
}

function permissions(item: Application) {
  return item.permissions.length > 0 ? (
    <ul className="space-y-0.5">
      {item.permissions.map((scope) => <li className="break-all" key={scope}>{scope}</li>)}
    </ul>
  ) : "None";
}

export function ConnectedApplications({
  workspaceId, setup = false, review = false, oauthStatus, onReady,
}: {
  workspaceId: string; setup?: boolean; review?: boolean; oauthStatus?: string; onReady?: () => void;
}) {
  const [items, setItems] = useState<Application[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [confirm, setConfirm] = useState<string | null>(null);
  const [revoke, setRevoke] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void catalogRequest(workspaceId).then((apps) => {
      if (active) {
        setItems(apps);
        onReady?.();
      }
    }).catch((failure) => {
      if (active) setError(failure instanceof Error ? failure.message : "Applications are unavailable.");
    });
    return () => { active = false; };
  }, [workspaceId, onReady]);

  async function apply(item: Application, action: Action) {
    setBusy(item.key);
    setError("");
    try {
      const query = new URLSearchParams({ key: item.key, action });
      const response = await fetch("/api/applications?" + query, {
        method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ workspace_id: workspaceId, return_to_setup: setup, shared: item.shared }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Could not change the connection.");
      if (action === "connect") {
        openProviderConsent(data.provider as Provider, data.url);
        return;
      }
      setItems(await catalogRequest(workspaceId));
      setConfirm(null);
      setRevoke(null);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The application is unavailable.");
    } finally {
      setBusy(null);
    }
  }

  const visible = items?.filter((item) => review ? item.connected_email : !setup || item.requested_permissions.length > 0);
  return (
    <div className="space-y-4">
      {oauthStatus === "failed" && <p role="alert" className="text-sm text-red-700">Authorization was unsuccessful. Review the application status below.</p>}
      {oauthStatus === "connected" && <p role="status" className="text-sm text-accent">Provider authorization completed.</p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {!items && !error && <p role="status" className="text-sm text-muted-foreground">Loading applications…</p>}
      {review && visible?.length === 0 && <p className="text-sm text-muted-foreground">No permissions were granted. You can connect applications from Settings.</p>}
      <div className={review ? "space-y-2" : "grid gap-3 md:grid-cols-2"}>
        {visible?.map((item) => (
          <section key={item.key} aria-label={item.name} className="min-w-0 space-y-3 rounded-xl border border-border bg-white p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-1">
              <h3 className="font-semibold">{item.name}</h3>
              <span className={item.status === "live" || item.status === "mock" ? "text-sm font-semibold text-accent" : "text-sm text-muted-foreground"}>
                {labels[item.status]}
              </span>
            </div>
            {!review && <p className="text-sm text-muted-foreground">{item.description}</p>}
            <dl className="space-y-2 text-sm">
              <div><dt className="font-medium">Connected email</dt><dd className="break-all">{item.connected_email ?? "None"}</dd></div>
              <div><dt className="font-medium">{item.status === "mock" ? "Simulated permissions" : "Granted permissions"}</dt><dd>{permissions(item)}</dd></div>
              {!review && <>
                <div><dt className="font-medium">Last synchronization</dt><dd>{displayDate(item.last_synced_at, "Never")}</dd></div>
                <div><dt className="font-medium">Credentials</dt><dd>{credentials[item.credential]}{item.expires_at && " · " + displayDate(item.expires_at, "")}</dd></div>
              </>}
            </dl>
            {item.last_error && <p className="text-sm text-red-700">{item.last_error}</p>}
            {!review && <>
              {item.can_mock && !item.can_connect && <p className="text-xs text-muted-foreground">Live authorization requires local OAuth configuration.</p>}
              <div className="flex flex-wrap gap-2">
                {item.requested_permissions.length > 0 && <button type="button" className={button}
                  disabled={busy !== null || !item.can_connect} onClick={() => void apply(item, "connect")}>
                  {item.expires_at ? "Reconnect" : "Connect"}
                </button>}
                {item.can_mock && item.status !== "mock" && <button type="button" className={button}
                  disabled={busy !== null} onClick={() => void apply(item, "mock")}>Use mock</button>}
                {item.can_disconnect && <button type="button" className={button} disabled={busy !== null}
                  onClick={() => item.shared ? setConfirm(item.key) : void apply(item, "disconnect")}>
                  {item.shared ? "Disconnect shared grant" : "Disconnect"}
                </button>}
              </div>
              {!setup && item.status === "live" && ["gmail", "google_calendar", "google_drive", "outlook", "microsoft_calendar"].includes(item.key) &&
                <Link className={button + " inline-block"} href={item.key === "google_drive" ? "/integrations#google-drive" : ["outlook", "microsoft_calendar"].includes(item.key) ? "/integrations#microsoft-workspace" : "/integrations#google-workspace"}>Open {item.name}</Link>}
              {!setup && item.can_revoke && (
                <button type="button" className={button} disabled={busy !== null}
                  onClick={() => setRevoke(item.key)}>Revoke Google consent</button>
              )}
              {revoke === item.key && <div className="space-y-2">
                <p className="text-sm">Google can revoke consent for this account across all applications using this project.</p>
                <button type="button" className={button} disabled={busy !== null}
                  onClick={() => void apply(item, "revoke")}>Confirm revocation</button>{" "}
                <button type="button" className={button} onClick={() => setRevoke(null)}>Cancel</button>
              </div>}
              {confirm === item.key && <div className="space-y-2">
                <p className="text-sm">This also disconnects applications using the same provider grant.</p>
                <button type="button" className={button} disabled={busy !== null}
                  onClick={() => void apply(item, "disconnect")}>Confirm disconnect</button>{" "}
                <button type="button" className={button} onClick={() => setConfirm(null)}>Cancel</button>
              </div>}
            </>}
          </section>
        ))}
      </div>
    </div>
  );
}
