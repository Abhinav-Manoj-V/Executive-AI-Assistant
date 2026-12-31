import Link from "next/link";

import { ConnectedApplications } from "@/components/connected-applications";
import { getDashboard } from "@/lib/dashboard";

export default async function ApplicationsPage({
  searchParams,
}: { searchParams: Promise<{ oauth?: string }> }) {
  const { active_workspace } = await getDashboard();
  const { oauth } = await searchParams;
  return (
    <main className="mx-auto min-h-screen max-w-6xl space-y-5 px-4 py-6 sm:px-8">
      <Link href="/#settings" className="text-sm font-medium text-accent underline">Dashboard settings</Link>
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">Connected Applications</h1>
        <p className="mt-1 break-words text-sm text-muted-foreground">{active_workspace.name}</p>
      </header>
      <ConnectedApplications workspaceId={active_workspace.id} oauthStatus={oauth} />
      <Link href="/integrations" className="inline-block text-sm font-medium text-accent underline">Open live tools and approvals</Link>
    </main>
  );
}
