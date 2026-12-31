"use client";

import { useEffect, useId, useState, type FormEvent } from "react";

import { type Availability, type EmailDraft, type EventDraft, dateValue, displayTime, productivityApi } from "@/lib/productivity";

export const field = "w-full rounded-lg border border-border bg-white px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-accent";
export const button = "rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-[#0f554c] disabled:opacity-50";
export const secondary = "rounded-lg border border-border bg-white px-3 py-2 text-sm font-medium hover:border-accent disabled:opacity-50";
export const panel = "rounded-2xl border border-border bg-white p-4 sm:p-5";

export function message(error: unknown) {
  return error instanceof Error ? error.message : "The local request failed.";
}

export function formValues(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  return new FormData(event.currentTarget);
}

export function useResource<T>(resource: string, params: Record<string, string>, version: number) {
  const key = new URLSearchParams(params).toString();
  const [state, setState] = useState<{ data: T | null; error: string }>({ data: null, error: "" });
  useEffect(() => {
    let active = true;
    productivityApi<T>(resource, Object.fromEntries(new URLSearchParams(key)))
      .then((data) => { if (active) setState({ data, error: "" }); })
      .catch((error: unknown) => { if (active) setState({ data: null, error: message(error) }); });
    return () => { active = false; };
  }, [resource, key, version]);
  return state;
}

export function MailEditor({ value, busy, save }: { value: EmailDraft; busy: boolean; save: (draft: EmailDraft) => void }) {
  const bodyId = useId();
  return (
    <form className="grid gap-3" onSubmit={(event) => {
      const form = formValues(event);
      save({ ...value, recipient: String(form.get("recipient")), subject: String(form.get("subject")), body: String(form.get("body")) });
    }}>
      <label className="grid gap-1 text-sm">Recipient<input className={field} type="email" name="recipient" defaultValue={value.recipient} required maxLength={254} /></label>
      <label className="grid gap-1 text-sm">Subject<input className={field} name="subject" defaultValue={value.subject} required maxLength={160} /></label>
      <div className="grid gap-1 text-sm">
        <label htmlFor={bodyId}>Message</label>
        <textarea id={bodyId} className={field} name="body" defaultValue={value.body} rows={5} required maxLength={4000} />
      </div>
      <button className={button + " justify-self-start"} disabled={busy}>Save for review</button>
    </form>
  );
}

export function EventEditor({ value, zone, busy, save }: { value: EventDraft; zone: string; busy: boolean; save: (draft: EventDraft) => void }) {
  const [allDay, setAllDay] = useState(value.all_day);
  const local = (stamp: string) => /(?:Z|[+-]\d\d:\d\d)$/.test(stamp) ? dateValue(stamp, zone, true) : stamp;
  const [start, setStart] = useState(local(value.starts_at));
  const [end, setEnd] = useState(local(value.ends_at));
  const [slots, setSlots] = useState<Availability | null>(null);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState("");
  const normalize = (stamp: string) => allDay ? stamp.slice(0, 10) + "T00:00" : stamp;
  const disabled = busy || checking;
  const updateTime = (set: (stamp: string) => void, value: string) => {
    set(value.length === 10 ? value + "T00:00" : value);
    setSlots(null);
    setError("");
  };

  async function check() {
    setChecking(true);
    setError("");
    setSlots(null);
    try {
      const args = { starts_at: normalize(start), ends_at: normalize(end), ...(value.action === "update_event" ? { exclude: value.event_id } : {}) };
      setSlots(await productivityApi<Availability>("availability", args));
    } catch (error) {
      setError(message(error));
    } finally {
      setChecking(false);
    }
  }

  return (
    <form className="grid gap-3" onSubmit={(event) => {
      const form = formValues(event);
      save({
        ...value, title: String(form.get("title")), starts_at: normalize(start), ends_at: normalize(end), all_day: allDay,
        attendees: String(form.get("attendees")).split(",").map((email) => email.trim()).filter(Boolean),
      });
    }}>
      <label className="grid gap-1 text-sm">Event title<input className={field} name="title" defaultValue={value.title} required maxLength={160} /></label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={allDay} onChange={(event) => { setAllDay(event.target.checked); setSlots(null); }} /> All day</label>
      <div className="grid gap-3 md:grid-cols-2">
        <label className="grid gap-1 text-sm">Starts<input className={field} type={allDay ? "date" : "datetime-local"} value={allDay ? start.slice(0, 10) : start} onChange={(event) => updateTime(setStart, event.target.value)} required /></label>
        <label className="grid gap-1 text-sm">{allDay ? "Ends (exclusive)" : "Ends"}<input className={field} type={allDay ? "date" : "datetime-local"} value={allDay ? end.slice(0, 10) : end} onChange={(event) => updateTime(setEnd, event.target.value)} required /></label>
      </div>
      <p className="text-sm text-muted-foreground">Time zone · {zone}</p>
      <label className="grid gap-1 text-sm">Attendees (comma-separated)<input className={field} name="attendees" defaultValue={value.attendees.join(", ")} /></label>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={secondary} disabled={disabled || !start || !end} onClick={() => void check()}>Check availability</button>
        <button className={button} disabled={disabled}>Save for review</button>
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {slots && (
        <div className="space-y-2 text-sm" role="status">
          <p>{slots.conflicts.length ? "Conflicts: " + slots.conflicts.map(({ title }) => title).join(", ") : "The selected time is available."}</p>
          {!allDay && slots.conflicts.length > 0 && slots.suggestions.map((slot) => (
            <button type="button" key={slot.starts_at} className={secondary + " mr-2"} onClick={() => {
              setStart(dateValue(slot.starts_at, zone, true));
              setEnd(dateValue(slot.ends_at, zone, true));
              setSlots(null);
            }}>
              Use {displayTime(slot.starts_at, zone)}
            </button>
          ))}
        </div>
      )}
    </form>
  );
}
