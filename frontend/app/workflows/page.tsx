import { LayoutDashboard, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { WorkflowWorkspace } from "@/components/workflows/workspace";
import { getDashboard } from "@/lib/dashboard";

export default async function WorkflowsPage({ searchParams }: { searchParams: Promise<{ run?: string }> }) {
  const { active_workspace, user } = await getDashboard();
  const { run } = await searchParams;
  return (
    <main className="mx-auto min-h-screen max-w-7xl px-4 py-5 sm:px-8 sm:py-8">
      <header className="mb-6 flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="flex items-center gap-3">
          <span className="rounded-xl bg-[#142c28] p-2.5 text-white"><ShieldCheck size={20} aria-hidden /></span>
          <div><p className="text-sm font-semibold">Executive AI Assistant</p><p className="text-sm text-muted-foreground">{active_workspace.name}</p></div>
        </div>
        <Link href="/" className="inline-flex items-center gap-2 rounded-lg border border-border bg-white px-3 py-2 text-sm"><LayoutDashboard size={16} aria-hidden /> Dashboard</Link>
      </header>
      <WorkflowWorkspace key={active_workspace.id} initial={typeof run === "string" ? run : undefined} timezone={user.timezone} />
    </main>
  );
}
