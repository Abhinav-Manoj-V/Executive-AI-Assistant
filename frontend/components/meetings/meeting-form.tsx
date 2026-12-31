"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { explain, localDateValue, meetingApi, type Meeting } from "@/lib/meetings";

export const button = "inline-flex items-center justify-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium hover:border-accent disabled:opacity-50";
export const primary = "inline-flex items-center justify-center gap-2 rounded-lg bg-accent px-3 py-2 text-sm font-medium text-white hover:bg-[#0f554c] disabled:opacity-50";
export const input = "mt-1 w-full rounded-lg border border-border bg-white px-3 py-2 text-sm";
export const panel = "min-w-0 rounded-2xl border border-border bg-white p-4 sm:p-5";

export function MeetingForm({ meeting, visibility, saved, cancel }: {
  meeting?: Meeting; visibility: Meeting["visibility"]; saved: (row: Meeting) => void; cancel: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [proposed, setProposed] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      const row = await meetingApi<Meeting>(meeting ? { meeting: meeting.id } : {}, {
        title: String(form.get("title")),
        held_at: new Date(String(form.get("held_at"))).toISOString(),
        series: String(form.get("series")).trim() || null,
        attendees: String(form.get("attendees")).split(",").map((name) => name.trim()).filter(Boolean),
        visibility: form.get("visibility"),
        ...(meeting ? { revision: meeting.revision } : {}),
      });
      if (meeting) setProposed(true);
      else saved(row);
    } catch (error) {
      setError(explain(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={panel + " grid gap-3"} onSubmit={(event) => void submit(event)}>
      <h2 className="text-lg font-semibold">{meeting ? "Edit meeting" : "New meeting"}</h2>
      <label className="text-sm font-medium">Meeting title
        <input name="title" className={input} defaultValue={meeting?.title} maxLength={160} required />
      </label>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-sm font-medium">Meeting date and time
          <input name="held_at" type="datetime-local" className={input} defaultValue={localDateValue(meeting?.held_at ?? new Date().toISOString())} required />
        </label>
        <label className="text-sm font-medium">Visibility
          <select name="visibility" className={input} defaultValue={meeting?.visibility ?? visibility}>
            <option value="private">Private</option><option value="workspace">Workspace members</option>
          </select>
        </label>
      </div>
      <label className="text-sm font-medium">Recurring series
        <input name="series" className={input} defaultValue={meeting?.series ?? ""} maxLength={120} />
      </label>
      <label className="text-sm font-medium">Attendees (comma-separated)
        <input name="attendees" className={input} defaultValue={meeting?.attendees.join(", ")} maxLength={4800} />
      </label>
      <div className="flex flex-wrap gap-2">
        <button className={primary} disabled={busy || proposed}>{meeting ? "Request meeting change" : "Create meeting"}</button>
        <button type="button" className={button} disabled={busy} onClick={cancel}>Cancel</button>
      </div>
      {proposed && <p role="status" className="text-sm">Change requested. <Link href="/approval-centre" className="text-accent underline">Open Approval Centre</Link></p>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </form>
  );
}
