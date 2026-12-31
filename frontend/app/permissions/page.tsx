import Link from "next/link";
import { ReviewWorkspace } from "@/components/review-workspace";
import { getDashboard } from "@/lib/dashboard";

export default async function Permissions() {
  const { active_workspace } = await getDashboard();
  return (
    <main className="mx-auto max-w-5xl space-y-5 px-4 py-7 sm:px-8">
      <nav className="flex gap-4 text-sm text-accent"><Link href="/">Dashboard</Link><Link href="/approval-centre">Approval Centre</Link></nav>
      <header><h1 className="text-3xl font-semibold">Permissions</h1><p>{active_workspace.name}</p></header>
      <p className="text-sm text-muted-foreground">Control assistant capabilities here. Manage provider OAuth access in <Link className="text-accent underline" href="/connected-applications">Connected Applications</Link>. Sensitive operations each require approval.</p>
      <ReviewWorkspace onlyPermissions />
    </main>
  );
}
