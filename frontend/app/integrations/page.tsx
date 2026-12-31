import Link from "next/link";
import { IntegrationsWorkspace } from "@/components/integrations-workspace";
import { getDashboard } from "@/lib/dashboard";

export default async function IntegrationsPage() {
  const { active_workspace } = await getDashboard();
  return (
    <main className="mx-auto min-h-screen max-w-6xl px-4 py-6 sm:px-8">
      <Link href="/" className="text-sm font-medium text-accent underline">Dashboard</Link>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight">Integrations</h1>
      <p className="mb-5 mt-1 text-sm text-muted-foreground">{active_workspace.name}</p>
      <IntegrationsWorkspace key={active_workspace.id} />
    </main>
  );
}
