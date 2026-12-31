import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { backendUrl, sessionCookie, sessionHeaders } from "@/lib/backend";
import type { Visibility, Workspace } from "@/lib/workspace";

type Dashboard = {
  user: { full_name: string; email: string; timezone: string; setup_pending: boolean; onboarding_step: number; has_password: boolean; local_email_verified: boolean; local_account_mail: boolean };
  active_workspace: Workspace;
  workspaces: Workspace[];
  member_count: number;
  meeting_visibility: Visibility;
  audit_events: Array<{ id: string; actor_name: string | null; action: string; created_at: string }> | null;
};

export async function getDashboard(): Promise<Dashboard> {
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token) redirect("/login");

  const response = await fetch(backendUrl("/api/v1/dashboard"), {
    cache: "no-store",
    headers: sessionHeaders(token),
    signal: AbortSignal.timeout(4500),
  });
  if (response.status === 401) redirect("/login");
  if (!response.ok) throw new Error("Workspace data is currently unavailable.");
  return response.json();
}

export async function getProductivityStatus() {
  const token = (await cookies()).get(sessionCookie)?.value;
  const response = await fetch(backendUrl("/api/v1/productivity/status"), {
    cache: "no-store", headers: sessionHeaders(token), signal: AbortSignal.timeout(4500),
  }).catch(() => null);
  if (!response?.ok) return null;
  return await response.json() as import("@/lib/productivity").ProductivityStatus;
}

export async function getWorkflowOverview() {
  const token = (await cookies()).get(sessionCookie)?.value;
  const response = await fetch(backendUrl("/api/v1/workflows/overview"), {
    cache: "no-store", headers: sessionHeaders(token), signal: AbortSignal.timeout(4500),
  }).catch(() => null);
  if (!response?.ok) return null;
  return await response.json() as import("@/lib/workflows").WorkflowOverview;
}
