"use client";

import { ShieldCheck } from "lucide-react";
import { useState, type ReactNode } from "react";

import { EventEditor, MailEditor, secondary } from "@/components/productivity/forms";
import type { Approval } from "@/lib/assistant";
import { type Action, displayTime } from "@/lib/productivity";

const states = {
  pending: "Awaiting approval", approved: "Approved", rejected: "Rejected", superseded: "Replaced by an edit",
  expired: "Expired", failed: "Failed",
};
const titles = {
  set_meeting_visibility: "Set default meeting privacy",
  send_email: "Send mock email",
  create_event: "Create mock calendar event",
  update_event: "Update mock calendar event",
  cancel_event: "Cancel mock calendar event",
  delete_task: "Delete local task", edit_meeting: "Modify meeting",
  delete_document: "Delete document", share_document: "Share document",
};

function reviewedFields(action: Action, zone: string): [string, ReactNode][] {
  if (action.action === "set_meeting_visibility") {
    return [["Proposed visibility", action.meeting_visibility === "private" ? "Private" : "Workspace members"]];
  }
  if (action.action === "send_email") {
    return [["Recipient", action.recipient], ["Subject", action.subject], ["Message", action.body]];
  }
  if (action.action === "delete_task") {
    return [["Task", action.title], ["Linked reminders to delete", action.reminder_count ?? 0]];
  }
  if (action.action === "edit_meeting") return [["Meeting", action.title], ["When", displayTime(action.held_at, zone)], ["Visibility", action.visibility], ["Attendees", action.attendees.join(", ")]];
  if ("document_id" in action) return [["Document", action.title], ["Resource", action.document_id]];
  const dateOnly = "all_day" in action && action.all_day;
  return [
    ["Event", action.title],
    ["Starts", action.starts_at ? displayTime(action.starts_at, zone, dateOnly) : ""],
    [dateOnly ? "Ends (exclusive)" : "Ends", action.ends_at ? displayTime(action.ends_at, zone, dateOnly) : ""],
    ["Attendees", action.attendees?.join(", ") || "None"],
  ];
}

export function ApprovalCard({
  approval, workspace, timezone, busy, onDecision, onEdit,
}: {
  approval: Approval;
  workspace: string;
  timezone: string;
  busy: boolean;
  onDecision: (decision: "approve" | "reject") => void;
  onEdit: (action: Action) => void;
}) {
  const [editing, setEditing] = useState(false);
  const proposal = approval.proposal;
  const canEdit = ["send_email", "create_event", "update_event", "set_meeting_visibility"].includes(proposal.action);
  const title = titles[proposal.action];
  const [visibility, setVisibility] = useState(approval.meeting_visibility ?? "private");

  return (
    <article aria-label={(proposal.action === "set_meeting_visibility" ? "Meeting privacy approval" : title) + " · " + states[approval.status]} className="rounded-xl border border-border bg-[#f8fbf9] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="inline-flex items-center gap-2 font-semibold"><ShieldCheck className="text-accent" size={18} aria-hidden />{title}</h3>
        <span className="rounded bg-[#e5f1eb] px-2 py-0.5 text-xs font-semibold text-[#28544b]">{states[approval.status]}</span>
      </div>
      <dl className="mt-3 grid gap-1 text-sm sm:grid-cols-[10rem_1fr]">
        <dt className="text-muted-foreground">Workspace</dt><dd>{workspace}</dd>
        {reviewedFields(proposal, timezone).map(([label, value]) => (
          <div className="contents" key={label}>
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="whitespace-pre-wrap break-words font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      {approval.result && <p className="mt-3 text-sm">{approval.result}</p>}
      {approval.status === "pending" && (editing ? (
        <div className="mt-4 space-y-3">
          {proposal.action === "send_email" && <MailEditor value={proposal} busy={busy} save={onEdit} />}
          {(proposal.action === "create_event" || proposal.action === "update_event") &&
            <EventEditor value={proposal} zone={timezone} busy={busy} save={onEdit} />}
          {proposal.action === "set_meeting_visibility" && (
            <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => {
              event.preventDefault();
              onEdit({ ...proposal, meeting_visibility: visibility });
            }}>
              <label className="grid gap-1 text-sm">Revised visibility
                <select className={secondary} value={visibility} disabled={busy} onChange={(e) => setVisibility(e.target.value === "private" ? "private" : "workspace")}>
                  <option value="private">Private</option><option value="workspace">Workspace members</option>
                </select>
              </label>
              <button className={secondary} disabled={busy || visibility === proposal.meeting_visibility}>Save for review</button>
            </form>
          )}
          <button type="button" className={secondary} onClick={() => setEditing(false)} disabled={busy}>Cancel</button>
        </div>
      ) : (
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" className="rounded-lg bg-accent px-4 py-1.5 text-sm font-semibold text-white hover:bg-[#0f554c] disabled:opacity-50" onClick={() => onDecision("approve")} disabled={busy}>Approve</button>
          <button type="button" className={secondary} onClick={() => onDecision("reject")} disabled={busy}>Reject</button>
          {canEdit && <button type="button" className={secondary} onClick={() => setEditing(true)} disabled={busy}>Edit proposal</button>}
        </div>
      ))}
    </article>
  );
}
