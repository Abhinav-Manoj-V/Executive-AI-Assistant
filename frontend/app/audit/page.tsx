import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { backendUrl, sessionCookie, sessionHeaders } from "@/lib/backend";
import { getDashboard } from "@/lib/dashboard";

const filterOptions = {
  period: {
    today: "Today", yesterday: "Yesterday", "7days": "Last seven days",
    "30days": "Last thirty days", custom: "Custom date range",
  },
  application: {
    application: "Executive AI Assistant", assistant: "Assistant", mock_mail: "Mock inbox",
    mock_calendar: "Mock Calendar", gmail: "Gmail", google_calendar: "Google Calendar",
    google_drive: "Google Drive", google_tasks: "Google Tasks", outlook: "Outlook",
    microsoft_calendar: "Microsoft Calendar", google: "Google", microsoft: "Microsoft",
    tasks: "Tasks", reminders: "Reminders", meetings: "Meetings", knowledge: "Knowledge", n8n: "n8n", workflows: "Workflows", openai: "OpenAI", ollama: "Ollama",
  },
  category: {
    account: "Account", security: "Security", applications: "Applications", permissions: "Permissions",
    assistant: "Assistant", email: "Email", calendar: "Calendar", tasks: "Tasks", reminders: "Reminders",
    meetings: "Meetings", knowledge: "Knowledge", automation: "Automation", approvals: "Approvals",
    external: "External", other: "Other",
  },
  status: {
    completed: "Completed", failed: "Failed", denied: "Denied", pending: "Pending", approved: "Approved",
    rejected: "Rejected", expired: "Expired", attempted: "Attempted", unknown: "Unconfirmed",
    superseded: "Superseded",
  },
  actor: { user: "User", assistant: "AI assistant", automation: "Automation", system: "System" },
};

type Activity = {
  id: string;
  workspace_id: string;
  user_id: string | null;
  timestamp: string;
  actor: keyof typeof filterOptions.actor;
  status: keyof typeof filterOptions.status;
  category: keyof typeof filterOptions.category;
  action: string;
  description: string;
  application: keyof typeof filterOptions.application | null;
  mode: string | null;
  resource_id: string | null;
  permission: string | null;
  approval_id: string | null;
  workflow_id: string | null;
  correlation_id: string | null;
  error: string | null;
};

type Totals = Record<string, number>;
type AuditReport = {
  events: Activity[];
  page: number;
  total: number;
  timezone: string;
  today: Totals;
  pending_approvals: number | null;
  daily_summary: Totals;
  daily_completed_categories: Partial<Record<keyof typeof filterOptions.category, number>>;
  local_date: string;
};

const control = "min-w-0 rounded-lg border bg-background px-3 py-2 text-sm";
const linkClass = "rounded-lg border px-3 py-2 text-sm hover:bg-muted";

function Filter({ name, label, value }: {
  name: keyof typeof filterOptions; label: string; value: string;
}) {
  return (
    <label className="grid gap-1 text-sm font-medium">
      {label}
      <select className={control} name={name} defaultValue={value}>
        {name !== "period" && <option value="">All</option>}
        {Object.entries(filterOptions[name]).map(([key, title]) => (
          <option key={key} value={key}>{title}</option>
        ))}
      </select>
    </label>
  );
}

function Event({ item, time }: { item: Activity; time: Intl.DateTimeFormat }) {
  const details = [
    ["Activity ID", item.id], ["User ID", item.user_id], ["Workspace ID", item.workspace_id],
    ["Action", item.action], ["Application", item.application && filterOptions.application[item.application]],
    ["Resource ID", item.resource_id], ["Permission", item.permission], ["Approval ID", item.approval_id],
    ["Workflow ID", item.workflow_id], ["Correlation ID", item.correlation_id], ["Error", item.error],
  ];
  return (
    <li className="border-b last:border-0">
      <details className="px-4 py-3">
        <summary className="cursor-pointer">
          <span className="font-medium">{item.description}</span>
          <span className="ml-2 rounded-full border px-2 py-0.5 text-xs">{filterOptions.status[item.status]}</span>
          <span className="mt-1 block pl-4 text-sm text-muted-foreground">
            <time dateTime={item.timestamp}>{time.format(new Date(item.timestamp))}</time>
            {" · "}{filterOptions.actor[item.actor]}{" · "}{filterOptions.category[item.category]}
            {item.mode ? " · " + ({ mock: "Mock", live: "Live", local: "Local" }[item.mode] ?? item.mode) : ""}
          </span>
        </summary>
        <dl className="mt-3 grid gap-3 rounded-lg bg-muted/40 p-3 text-sm sm:grid-cols-2">
          {details.filter(([, value]) => value).map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="font-medium">{label}</dt>
              <dd className="break-all text-muted-foreground">{value}</dd>
            </div>
          ))}
        </dl>
      </details>
    </li>
  );
}

export default async function AuditPage({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { user, active_workspace } = await getDashboard();
  if (user.setup_pending) redirect("/setup");
  const supplied = await searchParams;
  const query = new URLSearchParams();
  for (const name of ["period", "start", "end", "application", "category", "status", "actor", "page"]) {
    const value = supplied[name];
    if (typeof value === "string" && value) query.set(name, value);
  }
  const token = (await cookies()).get(sessionCookie)?.value;
  const response = await fetch(backendUrl("/api/v1/audit?" + query), {
    cache: "no-store", headers: sessionHeaders(token), signal: AbortSignal.timeout(5000),
  }).catch(() => null);
  if (response?.status === 401) redirect("/login");
  const report: AuditReport | null = response?.ok ? await response.json() : null;
  const error = response?.status === 403 ? "Your workspace role cannot open the audit trail."
    : response?.status === 422 ? "Check the date range and filters, then try again."
      : "Audit activity is currently unavailable.";
  const exportQuery = new URLSearchParams(query);
  exportQuery.delete("page");
  const time = report && new Intl.DateTimeFormat("en", {
    timeZone: report.timezone, dateStyle: "medium", timeStyle: "short",
  });
  const pageUrl = (page: number) => {
    const params = new URLSearchParams(query);
    params.set("page", String(page));
    return "/audit?" + params;
  };
  return (
    <main className="mx-auto max-w-6xl space-y-7 px-4 py-7 sm:px-8">
      <nav aria-label="Audit navigation" className="flex flex-wrap gap-4 text-sm text-accent">
        <Link href="/">Dashboard</Link><Link href="/approval-centre">Approval Centre</Link>
      </nav>
      <header>
        <p className="text-sm font-medium text-accent">{active_workspace.name}</p>
        <h1 className="mt-1 text-3xl font-semibold">Audit &amp; Activity</h1>
        {active_workspace.role === "administrator" && (
          <p className="mt-2 text-sm text-muted-foreground">Administrator view of account, permission, and security activity.</p>
        )}
      </header>
      {report && (
        <>
          <section aria-labelledby="daily-overview">
            <h2 id="daily-overview" className="mb-3 text-xl font-semibold">Today’s activity</h2>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {[
                ["Total activities", report.today.total], ["Completed", report.today.completed],
                ["Failed", report.today.failed], ["Denied", report.today.denied],
                ["Pending approvals", report.pending_approvals], ["Workflow activities", report.today.automation],
              ].filter(([, count]) => count !== null).map(([label, count]) => (
                <div key={label} className="rounded-xl border bg-card p-4">
                  <p className="text-sm text-muted-foreground">{label}</p>
                  <p className="mt-1 text-2xl font-semibold">{count}</p>
                </div>
              ))}
            </div>
          </section>
          {active_workspace.role === "executive" && (
            <section className="rounded-xl border bg-card p-4" aria-labelledby="daily-ai-summary">
              <h2 id="daily-ai-summary" className="text-lg font-semibold">Daily AI Activity Summary</h2>
              <p className="mt-1 text-sm text-muted-foreground">{report.local_date} · {report.timezone}</p>
              <p className="mt-2 text-sm">
                {report.daily_summary.total === 0 ? "No assistant or automation activity recorded today."
                  : `${report.daily_summary.completed} completed, ${report.daily_summary.failed} failed, ${report.daily_summary.denied} denied, and ${report.daily_summary.unknown} unconfirmed. ${report.daily_summary.pending} pending and ${report.daily_summary.attempted} attempted activity records.`}
              </p>
              {Object.keys(report.daily_completed_categories).length > 0 && (
                <ul aria-label="Completed activity by category" className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
                  {Object.entries(report.daily_completed_categories).map(([key, count]) => (
                    <li key={key}>{filterOptions.category[key as keyof typeof filterOptions.category]} {count}</li>
                  ))}
                </ul>
              )}
            </section>
          )}
        </>
      )}
      {response?.status !== 403 && (
        <form action="/audit" aria-label="Activity filters" className="grid gap-3 rounded-xl border p-4 sm:grid-cols-2 lg:grid-cols-4">
          <Filter name="period" label="Date range" value={query.get("period") ?? "today"} />
          <Filter name="application" label="Connected application" value={query.get("application") ?? ""} />
          <Filter name="category" label="Category" value={query.get("category") ?? ""} />
          <Filter name="status" label="Execution status" value={query.get("status") ?? ""} />
          <Filter name="actor" label="Actor type" value={query.get("actor") ?? ""} />
          <label className="grid gap-1 text-sm font-medium">Start date (custom)
            <input type="date" className={control} name="start" defaultValue={query.get("start") ?? ""} />
          </label>
          <label className="grid gap-1 text-sm font-medium">End date (custom)
            <input type="date" className={control} name="end" defaultValue={query.get("end") ?? ""} />
          </label>
          <div className="flex flex-wrap items-end gap-2">
            <button className="rounded-lg bg-accent px-3 py-2 text-sm font-medium text-accent-foreground" type="submit">Apply filters</button>
            <Link href="/audit" className={linkClass}>Reset</Link>
          </div>
        </form>
      )}
      {report && time ? (
        <section aria-labelledby="timeline">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 id="timeline" className="text-xl font-semibold">Activity timeline <span className="text-sm text-muted-foreground">({report.total})</span></h2>
            <div className="flex flex-wrap gap-2">
              <a className={linkClass} href={"/api/audit/export/csv?" + exportQuery}>Export CSV</a>
              <a className={linkClass} href={"/api/audit/export/print?" + exportQuery} target="_blank" rel="noopener">Printable report</a>
            </div>
          </div>
          {report.events.length ? (
            <ol className="rounded-xl border bg-card">{report.events.map((event) => <Event key={event.id} item={event} time={time} />)}</ol>
          ) : <p className="rounded-xl border p-4 text-muted-foreground">No activity matches these filters.</p>}
          {(report.page > 1 || report.page * 40 < report.total) && (
            <nav aria-label="Timeline pagination" className="mt-3 flex gap-3">
              {report.page > 1 && <Link className={linkClass} href={pageUrl(report.page - 1)}>Previous</Link>}
              {report.page * 40 < report.total && report.page < 1000 && <Link className={linkClass} href={pageUrl(report.page + 1)}>Next</Link>}
            </nav>
          )}
        </section>
      ) : <p role="alert" className="rounded-xl border p-4">{error}</p>}
    </main>
  );
}
