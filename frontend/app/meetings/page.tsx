import { LayoutDashboard, ListTodo, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { MeetingsWorkspace } from "@/components/meetings/workspace";
import { getDashboard } from "@/lib/dashboard";

export default async function MeetingsPage({ searchParams }: { searchParams: Promise<{ meeting?: string }> }) {
  const { active_workspace, meeting_visibility, user } = await getDashboard();
  const { meeting } = await searchParams;
  return (
    <main className="mx-auto min-h-screen max-w-7xl px-4 py-5 sm:px-8 sm:py-8">
      <header className="mb-7 flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="flex items-center gap-3">
          <span className="rounded-xl bg-[#142c28] p-2.5 text-white"><ShieldCheck size={20} aria-hidden /></span>
          <div><p className="text-sm font-semibold">Executive AI Assistant</p><p className="text-sm text-muted-foreground">{active_workspace.name}</p></div>
        </div>
        <nav aria-label="Workspace" className="flex gap-2">
          <Link href="/" className="inline-flex items-center gap-2 rounded-lg border border-border bg-white px-3 py-2 text-sm"><LayoutDashboard size={16} aria-hidden /> Dashboard</Link>
          <Link href="/productivity?view=tasks" className="inline-flex items-center gap-2 rounded-lg border border-border bg-white px-3 py-2 text-sm"><ListTodo size={16} aria-hidden /> Tasks</Link>
        </nav>
      </header>
      <MeetingsWorkspace key={active_workspace.id} initial={typeof meeting === "string" ? meeting : undefined} visibility={meeting_visibility} timezone={user.timezone} />
    </main>
  );
}
