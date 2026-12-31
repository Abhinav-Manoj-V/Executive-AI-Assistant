import { ShieldCheck } from "lucide-react";
import { redirect } from "next/navigation";

import { LogoutButton } from "@/components/identity-forms";
import { WorkspaceOnboarding } from "@/components/workspace-onboarding";
import { getDashboard } from "@/lib/dashboard";

export default async function Setup({
  searchParams,
}: { searchParams: Promise<{ oauth?: string }> }) {
  const { user, active_workspace } = await getDashboard();
  const { oauth } = await searchParams;
  if (!user.setup_pending) redirect("/");

  return (
    <main className="mx-auto max-w-5xl space-y-5 px-4 py-6 sm:px-8 sm:py-10">
      <header className="flex flex-wrap items-end justify-between gap-3 rounded-2xl bg-[#142c28] p-5 text-white sm:p-8">
        <div>
          <ShieldCheck size={26} aria-hidden />
          <h1 className="mt-3 text-3xl font-semibold">Workspace setup</h1>
          <p className="mt-1 break-words text-sm text-[#d3e8e3]">{active_workspace.name}</p>
        </div>
        <LogoutButton />
      </header>
      <WorkspaceOnboarding workspaceId={active_workspace.id} initialStep={user.onboarding_step} oauthStatus={oauth} />
    </main>
  );
}
