import { LayoutDashboard, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { AssistantWorkspace } from "@/components/assistant-workspace";
import { backendUrl } from "@/lib/backend";
import type { Capability } from "@/lib/integrations";
import { getDashboard } from "@/lib/dashboard";

export default async function AssistantPage() {
  const { active_workspace, user } = await getDashboard();
  const mode = await fetch(backendUrl("/api/v1/integrations/capabilities"), { cache: "no-store", signal: AbortSignal.timeout(4000) })
    .then(async (response) => response.ok ? ((await response.json()) as Capability).assistant_mode : undefined).catch(() => undefined);
  return (
    <main className="mx-auto min-h-screen max-w-7xl px-4 py-5 sm:px-8 sm:py-8">
      <header className="mb-6 flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="flex min-w-0 items-center gap-3">
          <span className="rounded-xl bg-[#142c28] p-2.5 text-white"><ShieldCheck size={20} aria-hidden /></span>
          <div>
            <p className="text-sm font-semibold">Executive AI Assistant</p>
            <p className="break-words text-sm text-muted-foreground">{active_workspace.name}</p>
          </div>
        </div>
        <Link
          href="/"
          className="inline-flex items-center gap-2 rounded-lg border border-border bg-white px-3 py-2 text-sm font-medium hover:border-accent"
        >
          <LayoutDashboard size={16} aria-hidden /> Dashboard
        </Link>
      </header>
      <AssistantWorkspace key={active_workspace.id} workspace={active_workspace.name} timezone={user.timezone} provider={mode} />
    </main>
  );
}
