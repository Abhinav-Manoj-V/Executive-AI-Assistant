export type EmailDraft = { action: "send_email"; recipient: string; subject: string; body: string; reply_to_id: string | null };
export type EventFields = { title: string; starts_at: string; ends_at: string; attendees: string[]; all_day: boolean };
export type EventDraft = EventFields & ({ action: "create_event" } | { action: "update_event"; event_id: string; revision: number });
export type Action = EmailDraft | EventDraft |
  { action: "set_meeting_visibility"; meeting_visibility: "private" | "workspace" } |
  { action: "cancel_event"; event_id: string; revision: number; title?: string; starts_at?: string; ends_at?: string; attendees?: string[] } |
  { action: "delete_task"; task_id: string; revision: number; title?: string; reminder_count?: number } |
  { action: "edit_meeting"; meeting_id: string; revision: number; title: string; held_at: string; visibility: "private" | "workspace"; attendees: string[] } |
  { action: "delete_document" | "share_document"; document_id: string; revision: number; title?: string };
export type Mail = { id: string; direction: "inbox" | "sent"; sender: string; recipient: string; subject: string; important: boolean; created_at: string };
export type MailDetail = Mail & { body: string; summary: string; thread: (Mail & { body: string })[] };
export type CalendarEvent = EventFields & { id: string; revision: number; cancelled: boolean };
export type Task = {
  id: string; title: string; priority: "low" | "normal" | "high"; status: "pending" | "completed";
  due_at: string | null; email_id: string | null; revision: number;
};
export type Reminder = { id: string; title: string; due_at: string; task_id: string | null; dismissed: boolean };
export type Availability = { conflicts: CalendarEvent[]; suggestions: { starts_at: string; ends_at: string }[] };
export type ProductivityStatus = { important_emails: number; today_events: CalendarEvent[]; pending_tasks: number; overdue_tasks: number; due_reminders: number };

export function dateValue(value: string | number, zone: string, withTime = false) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit",
    ...(withTime ? { hour: "2-digit", minute: "2-digit", hourCycle: "h23" } as const : {}),
  }).formatToParts(new Date(value));
  const get = (key: string) => parts.find(({ type }) => type === key)?.value;
  return get("year") + "-" + get("month") + "-" + get("day") +
    (withTime ? "T" + get("hour") + ":" + get("minute") : "");
}

export function displayTime(value: string, zone: string, dateOnly = false) {
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: zone, dateStyle: "medium", ...(dateOnly ? {} : { timeStyle: "short" }),
  }).format(new Date(value));
}

export async function productivityApi<T>(resource: string, params: Record<string, string> = {}, body?: object): Promise<T> {
  const result = await fetch("/api/productivity?" + new URLSearchParams({ ...params, resource }), {
    cache: "no-store",
    ...(body === undefined ? {} : {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
    }),
  });
  const data = await result.json();
  if (!result.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The request failed.");
  return data;
}
