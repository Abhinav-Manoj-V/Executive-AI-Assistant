import { Activity, CircleAlert, CircleCheck, Database, Workflow } from "lucide-react";

import { RefreshStatus } from "@/components/refresh-status";
import { Card, CardContent } from "@/components/ui/card";
import { dependencies, getReadiness } from "@/lib/health";

const icons = { postgres: Database, qdrant: Database, n8n: Workflow };
const messages = {
  ready: "FastAPI is connected and all required services are ready.",
  degraded: "FastAPI is connected. One or more dependencies need attention.",
  offline: "FastAPI readiness could not be read. Check the backend and try again.",
};

export default async function Home() {
  const report = await getReadiness();
  const available = report.status !== "offline";
  const StatusIcon = report.status === "ready" ? CircleCheck : CircleAlert;

  return (
    <main className="mx-auto max-w-3xl px-5 py-10 sm:px-8 sm:py-20">
      <header className="mb-8 flex items-center gap-3 text-sm font-semibold">
        <span className="rounded-lg bg-accent p-2 text-white"><Activity size={18} aria-hidden /></span>
        Executive AI Assistant
      </header>

      <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Local environment</h1>
      <p className="mt-3 flex items-start gap-2 text-sm text-muted-foreground" role="status">
        <StatusIcon size={17} className="mt-0.5 shrink-0" aria-hidden />
        {messages[report.status]}
      </p>

      <Card aria-label="Service status" className="mt-6">
        <CardContent>
          <ul className="divide-y divide-border">
            {dependencies.map(([key, label]) => {
              const Icon = icons[key];
              const service = available ? report.checks[key] : "unknown";
              const description = service === "ready"
                ? "Ready"
                : service === "unavailable" ? "Unavailable" : "Unknown";
              return (
                <li key={key} className="flex flex-wrap items-center justify-between gap-2 py-4 first:pt-0 last:pb-0">
                  <span className="flex items-center gap-3 font-medium">
                    <Icon size={17} className="text-muted-foreground" aria-hidden />
                    {label}
                  </span>
                  <span className={service === "ready" ? "text-sm text-accent" : "text-sm text-muted-foreground"}>
                    {description}
                  </span>
                </li>
              );
            })}
          </ul>
        </CardContent>
      </Card>

      <RefreshStatus />
    </main>
  );
}
