"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApprovalCard } from "@/components/approval-card";
import { CalendarPanel } from "@/components/productivity/calendar";
import { button, message, panel, secondary, useResource } from "@/components/productivity/forms";
import { MailPanel } from "@/components/productivity/mail";
import { TasksPanel } from "@/components/productivity/tasks";
import type { Approval } from "@/lib/assistant";
import { type Action, productivityApi } from "@/lib/productivity";

const tabs = { inbox: "Inbox", calendar: "Calendar", tasks: "Tasks & reminders", approvals: "Approvals" };
export type ProductivityTab = keyof typeof tabs;

export function ProductivityHub({ tab, workspace, zone }: { tab: ProductivityTab; workspace: string; zone: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [version, setVersion] = useState(0);

  async function run(work: () => Promise<unknown>, success = "") {
    setBusy(true);
    setError("");
    setFeedback("");
    try {
      await work();
      setVersion((previous) => previous + 1);
      if (success) setFeedback(success);
    } catch (error) {
      setError(message(error));
    } finally {
      setBusy(false);
    }
  }

  function propose(action: Action) {
    void run(async () => {
      await productivityApi("approvals", {}, action);
      router.push("/productivity?view=approvals");
    }, "Proposal saved for review.");
  }

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">{tabs[tab]}</h1>
          <p className="mt-1 text-sm text-muted-foreground">Mock email and calendar · Local tasks and reminders</p>
        </div>
        <button type="button" className={secondary} disabled={busy} onClick={() => void run(async () => {
          const result = await productivityApi<{ loaded: boolean }>("demo", {}, {});
          setFeedback(result.loaded ? "Sample data loaded." : "Sample data is already available.");
        })}>Load sample data</button>
      </div>
      <nav aria-label="Productivity" className="mb-5 flex flex-wrap gap-2">
        {Object.entries(tabs).map(([key, label]) =>
          <Link key={key} href={"/productivity?view=" + key} aria-current={tab === key ? "page" : undefined} className={key === tab ? button : secondary}>{label}</Link>
        )}
      </nav>
      {error && <p role="alert" className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
      {feedback && <p role="status" className="mb-4 text-sm font-medium text-accent">{feedback}</p>}
      {tab === "inbox" && <MailPanel zone={zone} version={version} busy={busy} run={run} propose={propose} />}
      {tab === "calendar" && <CalendarPanel zone={zone} version={version} busy={busy} propose={propose} />}
      {tab === "tasks" && <TasksPanel zone={zone} version={version} busy={busy} run={run} propose={propose} />}
      {tab === "approvals" && <ApprovalsPanel version={version} busy={busy} workspace={workspace} zone={zone} run={run} />}
    </>
  );
}

function ApprovalsPanel({ version, busy, workspace, zone, run }: {
  version: number; busy: boolean; workspace: string; zone: string;
  run: (work: () => Promise<unknown>, success?: string) => Promise<void>;
}) {
  const { data, error } = useResource<Approval[]>("approvals", {}, version);
  return (
    <section aria-label="Action approvals" className="grid max-w-3xl gap-3">
      {error && <p className="text-sm text-red-700" role="alert">{error}</p>}
      {data?.length === 0 && <p className={panel + " text-sm text-muted-foreground"}>Email, calendar and task deletion proposals appear here.</p>}
      {data?.map((approval) => (
        <ApprovalCard key={approval.id} approval={approval} workspace={workspace} timezone={zone} busy={busy}
          onDecision={(decision) => void run(() => productivityApi("approvals", { id: approval.id, action: "decision" }, { decision }))}
          onEdit={(proposal) => void run(() => productivityApi("approvals", { id: approval.id, action: "edit" }, proposal), "Revised proposal saved for review.")}
        />
      ))}
    </section>
  );
}
