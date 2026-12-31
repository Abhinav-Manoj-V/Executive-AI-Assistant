import { Clock3, LockKeyhole, ShieldCheck, UsersRound } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";

import {
  LocalEmailVerification, LogoutButton, PasswordChange, ProfileName, ProfileSettings,
  WorkspacePolicy, WorkspaceSwitcher,
} from "@/components/identity-forms";
import { Card, CardContent } from "@/components/ui/card";
import { getDashboard, getProductivityStatus, getWorkflowOverview } from "@/lib/dashboard";
import { displayTime } from "@/lib/productivity";
import { roleLabel } from "@/lib/workspace";

const activityLabels: Record<string, string> = {
  signed_in: "Signed in",
  signed_out: "Signed out",
  signed_in_google: "Signed in with Google",
  account_registered: "Registered application account",
  account_registered_google: "Registered with Google",
  sign_in_failed: "Password sign-in failed",
  password_changed: "Changed application password",
  password_change_failed: "Password change failed",
  profile_updated: "Updated profile name",
  onboarding_completed: "Completed workspace setup",
  provider_permissions_changed: "Provider permissions changed",
  email_verify_requested: "Requested local email verification",
  local_email_verified: "Verified local test inbox",
  email_reset_requested: "Requested a password reset",
  password_reset: "Reset application password",
  authorization_denied: "Access denied",
  workspace_opened: "Opened workspace",
  settings_updated: "Updated personal settings",
  policy_updated: "Changed meeting privacy policy",
  assistant_proposed: "Requested action approval",
  assistant_approved: "Approved action",
  assistant_rejected: "Rejected action",
  assistant_edited: "Revised action proposal",
  meeting_created: "Created meeting",
  meeting_updated: "Updated meeting",
  meeting_source_uploaded: "Uploaded meeting source",
  meeting_action_converted: "Created meeting follow-up",
  meeting_action_rejected: "Dismissed meeting follow-up",
  knowledge_document_uploaded: "Uploaded knowledge document",
  knowledge_source_imported: "Imported knowledge source",
  knowledge_document_reindexed: "Requested document re-index",
  knowledge_document_deleted: "Removed knowledge document",
  workflow_followup_proposed: "Requested approval for a meeting follow-up",
};

export default async function Home() {
  const { user, active_workspace, workspaces, member_count, meeting_visibility, audit_events } =
    await getDashboard();
  if (user.setup_pending) redirect("/setup");
  const administrator = active_workspace.role === "administrator";
  const [productivity, operations] = await Promise.all([getProductivityStatus(), getWorkflowOverview()]);

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[235px_minmax(0,1fr)]">
      <aside className="flex flex-col gap-5 bg-[#142c28] px-5 py-5 text-white lg:min-h-screen lg:gap-9 lg:px-6 lg:py-7">
        <div className="flex items-center gap-3 text-sm font-semibold">
          <span className="rounded-lg bg-[#246658] p-2"><ShieldCheck size={19} aria-hidden /></span>
          Executive AI Assistant
        </div>
        <nav aria-label="Workspace navigation" className="flex flex-wrap items-center gap-2 text-sm lg:flex-col lg:items-stretch">
          <a href="#overview" className="rounded-lg bg-white/13 px-3 py-2 font-medium">Overview</a>
          <Link href="/assistant" className="rounded-lg px-3 py-2 hover:bg-white/10">Assistant</Link>
          <Link href="/productivity" className="rounded-lg px-3 py-2 hover:bg-white/10">Productivity</Link>
          <Link href="/meetings" className="rounded-lg px-3 py-2 hover:bg-white/10">Meetings</Link>
          <Link href="/knowledge" className="rounded-lg px-3 py-2 hover:bg-white/10">Knowledge</Link>
          <Link href="/workflows" className="rounded-lg px-3 py-2 hover:bg-white/10">Workflows</Link>
          <Link href="/permissions" className="rounded-lg px-3 py-2 hover:bg-white/10">Permissions</Link>
          <Link href="/approval-centre" className="rounded-lg px-3 py-2 hover:bg-white/10">Approval Centre</Link>
          {(active_workspace.role === "executive" || administrator) && <Link href="/audit" className="rounded-lg px-3 py-2 hover:bg-white/10">Audit &amp; Activity</Link>}
          <Link href="/integrations" className="rounded-lg px-3 py-2 hover:bg-white/10">Integrations</Link>
          <a href="#settings" className="rounded-lg px-3 py-2 hover:bg-white/10">Settings</a>
          {administrator && <a href="#activity" className="rounded-lg px-3 py-2 hover:bg-white/10">Audit activity</a>}
          <Link href="/status" className="rounded-lg px-3 py-2 hover:bg-white/10">System status</Link>
        </nav>
        <div className="border-t border-white/20 pt-4 lg:mt-auto">
          <p className="break-words text-sm font-semibold">{user.full_name}</p>
          <p className="break-all text-sm text-[#b6cfc8]">{user.email}</p>
          <LogoutButton />
        </div>
      </aside>

      <main id="overview" className="mx-auto w-full max-w-6xl min-w-0 px-5 py-7 sm:px-8 lg:px-11 lg:py-11">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-accent">{active_workspace.name}</p>
            <h1 className="mt-1 text-3xl font-semibold tracking-tight sm:text-4xl">Workspace overview</h1>
          </div>
          <WorkspaceSwitcher key={active_workspace.id} active={active_workspace.id} workspaces={workspaces} />
        </header>

        <div className="mt-6 grid gap-3 sm:grid-cols-3">
          {[
            { label: "Your role", value: roleLabel(active_workspace.role) + (active_workspace.is_owner ? " · Owner" : ""), Icon: ShieldCheck },
            { label: "Workspace members", value: String(member_count), Icon: UsersRound },
            { label: "Default meeting privacy", value: meeting_visibility === "private" ? "Private" : "Workspace", Icon: LockKeyhole },
          ].map(({ label, value, Icon }) => (
            <Card key={label} aria-label={label}>
              <CardContent className="flex items-start gap-3 p-4 sm:flex-col sm:p-5 xl:flex-row">
                <span className="rounded-lg bg-[#e7f4ee] p-2 text-accent"><Icon size={19} aria-hidden /></span>
                <div>
                  <h2 className="text-sm text-muted-foreground">{label}</h2>
                  <p className="mt-0.5 text-lg font-semibold">{value}</p>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        <Card aria-label="Today's productivity" className="mt-7">
          <CardContent>
            <h2 className="text-lg font-semibold">Today’s productivity</h2>
            {productivity ? (
              <>
                <div className="mt-3 flex flex-wrap gap-4 text-sm font-medium text-accent">
                  <Link href="/productivity">{productivity.important_emails} important emails</Link>
                  <Link href="/productivity?view=tasks">{productivity.pending_tasks} pending tasks · {productivity.overdue_tasks} overdue</Link>
                  <Link href="/productivity?view=tasks">{productivity.due_reminders} due reminders</Link>
                </div>
                <h3 className="mt-4 text-sm font-semibold"><Link href="/productivity?view=calendar">Today’s calendar</Link></h3>
                {productivity.today_events.length ? <ul className="mt-2 space-y-1 text-sm text-muted-foreground">
                  {productivity.today_events.map((event) => <li key={event.id}>{event.all_day ? "All day" : displayTime(event.starts_at, user.timezone)} · {event.title}</li>)}
                </ul> : <p className="mt-2 text-sm text-muted-foreground">No events today.</p>}
              </>
            ) : <p className="mt-2 text-sm text-muted-foreground">Productivity data is unavailable.</p>}
          </CardContent>
        </Card>

        {operations && (
          <Card aria-label="Executive briefings and notifications" className="mt-7">
            <CardContent>
              <h2 className="text-lg font-semibold">Briefings and notifications</h2>
              <div className="mt-3 flex flex-wrap gap-4 text-sm text-accent">
                <Link href={operations.briefing ? "/workflows?run=" + operations.briefing.id : "/workflows"}>
                  {operations.briefing?.title ?? "Generate an executive briefing"}
                </Link>
                <Link href="/workflows">{operations.unread} unread notifications</Link>
                {operations.meeting && <Link href={"/meetings?meeting=" + operations.meeting.id}>Recent meeting · {operations.meeting.title}</Link>}
              </div>
            </CardContent>
          </Card>
        )}

        <div id="settings" className="mt-7 grid scroll-mt-4 gap-4 xl:grid-cols-2">
          <Card aria-labelledby="personal-heading">
            <CardContent>
              <h2 id="personal-heading" className="flex items-center gap-2 text-lg font-semibold">
                <Clock3 size={18} className="text-accent" aria-hidden /> Personal settings
              </h2>
              <p className="mt-2 break-all text-sm text-muted-foreground">Application account · {user.email}</p>
              {user.local_account_mail && <LocalEmailVerification verified={user.local_email_verified} />}
              <p className="mt-3"><Link href="/connected-applications" className="text-sm font-medium text-accent underline">Connected Applications</Link></p>
              <ProfileName name={user.full_name} />
              <ProfileSettings timezone={user.timezone} />
              <h3 className="mt-6 border-t border-border pt-4 text-sm font-semibold">Password and sessions</h3>
              <PasswordChange hasPassword={user.has_password} />
            </CardContent>
          </Card>
          {administrator && (
            <Card aria-labelledby="policy-heading">
              <CardContent>
                <h2 id="policy-heading" className="text-lg font-semibold">Workspace policy</h2>
                <WorkspacePolicy key={active_workspace.id} visibility={meeting_visibility} />
              </CardContent>
            </Card>
          )}
        </div>

        {audit_events && (
          <Card id="activity" aria-labelledby="activity-heading" className="mt-7 scroll-mt-4">
            <CardContent>
              <h2 id="activity-heading" className="text-lg font-semibold">Audit activity</h2>
              {audit_events.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No activity yet.</p> : (
                <ul className="mt-2 divide-y divide-border">
                  {audit_events.map((entry) => (
                    <li key={entry.id} className="grid gap-1 py-3 text-sm sm:grid-cols-[1fr_auto]">
                      <div>
                        <p className="font-medium">{activityLabels[entry.action] ?? entry.action.replaceAll("_", " ")}</p>
                        <p className="text-muted-foreground">{entry.actor_name ?? "Former account"}</p>
                      </div>
                      <time dateTime={entry.created_at} className="text-muted-foreground">
                        {new Intl.DateTimeFormat("en-IN", {
                          dateStyle: "medium", timeStyle: "short", timeZone: user.timezone,
                        }).format(new Date(entry.created_at))}
                      </time>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        )}
      </main>
    </div>
  );
}
