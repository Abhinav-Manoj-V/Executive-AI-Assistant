"use client";

import { useState } from "react";

import { EventEditor, button, field, panel, secondary, useResource } from "@/components/productivity/forms";
import { type Action, type CalendarEvent, type EventDraft, dateValue, displayTime } from "@/lib/productivity";

export function CalendarPanel({ zone, version, busy, propose }: {
  zone: string; version: number; busy: boolean; propose: (data: Action) => void;
}) {
  const [day, setDay] = useState(() => dateValue(Date.now(), zone));
  const [days, setDays] = useState("1");
  const [draft, setDraft] = useState<EventDraft | null>(null);
  const { data, error } = useResource<CalendarEvent[]>("events", { day, days }, version);

  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <section className={panel} aria-label="Calendar">
        <div className="flex flex-wrap items-end gap-3">
          <label className="grid gap-1 text-sm">Calendar date<input className={field} type="date" value={day} onChange={(e) => { if (e.target.value) setDay(e.target.value); }} /></label>
          <label className="grid gap-1 text-sm">Calendar view<select className={field} value={days} onChange={(e) => setDays(e.target.value)}><option value="1">Day</option><option value="7">Week</option></select></label>
          <button type="button" className={button} onClick={() => setDraft({
            action: "create_event", title: "", starts_at: day + "T10:00", ends_at: day + "T10:30", attendees: [], all_day: false,
          })}>New event</button>
        </div>
        {error && <p className="mt-3 text-sm text-red-700" role="alert">{error}</p>}
        {data?.length === 0 && <p className="mt-5 text-sm text-muted-foreground">No events in this view.</p>}
        <ul className="mt-3 divide-y divide-border">
          {data?.map((event) => (
            <li key={event.id} className="py-4">
              <p className="font-semibold">{event.title}</p>
              <p className="text-sm text-muted-foreground">
                {event.all_day ? "All day · " : ""}{displayTime(event.starts_at, zone, event.all_day)}{event.all_day ? " until (exclusive) " : " – "}{displayTime(event.ends_at, zone, event.all_day)}
              </p>
              {event.attendees.length > 0 && <p className="mt-1 break-all text-sm text-muted-foreground">{event.attendees.join(", ")}</p>}
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" className={secondary} onClick={() => setDraft({
                  action: "update_event", event_id: event.id, revision: event.revision, title: event.title,
                  starts_at: event.starts_at, ends_at: event.ends_at, attendees: event.attendees, all_day: event.all_day,
                })}>Edit event</button>
                <button type="button" className={secondary} disabled={busy} onClick={() => propose({ action: "cancel_event", event_id: event.id, revision: event.revision })}>Propose cancellation</button>
              </div>
            </li>
          ))}
        </ul>
      </section>
      {draft && (
        <section aria-label="Event draft" className={panel}>
          <div className="mb-3 flex justify-between"><h2 className="font-semibold">Event draft</h2><button type="button" className={secondary} onClick={() => setDraft(null)}>Close draft</button></div>
          <EventEditor key={draft.action === "update_event" ? draft.event_id : "new"} value={draft} zone={zone} busy={busy} save={propose} />
        </section>
      )}
    </div>
  );
}
