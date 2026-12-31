import Link from "next/link";
import { ReviewWorkspace } from "@/components/review-workspace";
import { getDashboard } from "@/lib/dashboard";

export default async function ApprovalCentre() {
  const { active_workspace } = await getDashboard();
  return (
    <main className="mx-auto max-w-5xl space-y-5 px-4 py-7 sm:px-8">
      <nav className="flex gap-4 text-sm text-accent"><Link href="/">Dashboard</Link><Link href="/permissions">Permissions</Link></nav>
      <header><h1 className="text-3xl font-semibold">Approval Centre</h1><p>{active_workspace.name}</p></header>
      <ReviewWorkspace />
    </main>
  );
}
