"use client";

import { useEffect, useState } from "react";

import { button, field, formValues, panel, secondary, useResource } from "@/components/productivity/forms";
import type { Run } from "@/components/productivity/mail";
import { type Action, type Reminder, type Task, dateValue, displayTime, productivityApi } from "@/lib/productivity";

export function TasksPanel({ zone, version, busy, run, propose }: {
  zone: string; version: number; busy: boolean; run: Run; propose: (action: Action) => void;
}) {
  const [task, setTask] = useState<Task | null>(null);
  const [reminder, setReminder] = useState<Reminder | null>(null);
  const [clock, setClock] = useState(() => Date.now());
  const { data: tasks, error: taskError } = useResource<Task[]>("tasks", {}, version);
  const { data: reminders, error: reminderError } = useResource<Reminder[]>("reminders", {}, version);
  useEffect(() => {
    const id = window.setInterval(() => setClock(Date.now()), 30000);
    return () => window.clearInterval(id);
  }, []);
  return (
    <div className="grid items-start gap-4 xl:grid-cols-2">
      <section className={panel} aria-label="Tasks">
        <h2 className="mb-4 text-lg font-semibold">Tasks</h2>
        <form key={task?.id ?? "new"} className="grid gap-3" onSubmit={(event) => {
          const fields = formValues(event);
          void run(async () => {
            await productivityApi("tasks", task ? { id: task.id } : {}, {
              ...(task ? { revision: task.revision, status: task.status, email_id: task.email_id } : {}),
              title: fields.get("title"), priority: fields.get("priority"), due_at: fields.get("due") || null,
            });
            setTask(null);
            if (!task) (document.getElementById("task-title") as HTMLInputElement | null)?.form?.reset();
          }, "Task saved.");
        }}>
          <label className="grid gap-1 text-sm">Task title<input id="task-title" className={field} name="title" defaultValue={task?.title ?? ""} required maxLength={160} /></label>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="grid gap-1 text-sm">Priority<select className={field} name="priority" defaultValue={task?.priority ?? "normal"}><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option></select></label>
            <label className="grid gap-1 text-sm">Task due (optional)<input className={field} type="datetime-local" name="due" defaultValue={task?.due_at ? dateValue(task.due_at, zone, true) : ""} /></label>
          </div>
          <div className="flex flex-wrap gap-2"><button className={button} disabled={busy}>{task ? "Save task" : "Add task"}</button>{task && <button type="button" className={secondary} onClick={() => setTask(null)}>Cancel edit</button>}</div>
        </form>
        {taskError && <p className="mt-3 text-sm text-red-700" role="alert">{taskError}</p>}
        {tasks?.length === 0 && <p className="mt-4 text-sm text-muted-foreground">No tasks yet.</p>}
        <ul className="mt-3 divide-y divide-border">
          {tasks?.map(({ id, ...row }) => (
            <li key={id} className="py-3">
              <p className="font-semibold">{row.title}</p>
              <p className="text-sm text-muted-foreground">{row.priority} priority · {row.status === "completed" ? "Completed" : row.due_at && Date.parse(row.due_at) < clock ? "Overdue" : "Pending"}{row.due_at ? " · " + displayTime(row.due_at, zone) : ""}{row.email_id ? " · Email follow-up" : ""}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" className={secondary} onClick={() => setTask({ id, ...row })}>Edit task</button>
                <button type="button" className={secondary} disabled={busy} onClick={() => void run(
                  () => productivityApi("tasks", { id }, { ...row, status: row.status === "pending" ? "completed" : "pending" }),
                  "Task status updated.",
                )}>{row.status === "pending" ? "Complete" : "Reopen"}</button>
                <button type="button" className={secondary} disabled={busy} onClick={() => propose({ action: "delete_task", task_id: id, revision: row.revision })}>Propose deletion</button>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className={panel} aria-label="Reminders">
        <h2 className="mb-4 text-lg font-semibold">Reminders</h2>
        <form key={reminder?.id ?? "new"} className="grid gap-3" onSubmit={(event) => {
          const fields = formValues(event);
          void run(async () => {
            await productivityApi("reminders", reminder ? { id: reminder.id } : {}, {
              title: fields.get("title"), due_at: fields.get("due"), task_id: fields.get("task") || null,
              dismissed: reminder?.dismissed ?? false,
            });
            setReminder(null);
            if (!reminder) (document.getElementById("reminder-title") as HTMLInputElement | null)?.form?.reset();
          }, "Reminder saved.");
        }}>
          <label className="grid gap-1 text-sm">Reminder title<input id="reminder-title" className={field} name="title" defaultValue={reminder?.title ?? ""} required maxLength={160} /></label>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="grid gap-1 text-sm">Remind at<input className={field} type="datetime-local" name="due" defaultValue={reminder ? dateValue(reminder.due_at, zone, true) : ""} required /></label>
            <label className="grid gap-1 text-sm">Linked task<select className={field} name="task" defaultValue={reminder?.task_id ?? ""}><option value="">None</option>{tasks?.map((entry) => <option key={entry.id} value={entry.id}>{entry.title}</option>)}</select></label>
          </div>
          <div className="flex flex-wrap gap-2"><button className={button} disabled={busy}>{reminder ? "Save reminder" : "Add reminder"}</button>{reminder && <button type="button" className={secondary} onClick={() => setReminder(null)}>Cancel edit</button>}</div>
        </form>
        {reminderError && <p className="mt-3 text-sm text-red-700" role="alert">{reminderError}</p>}
        {reminders?.length === 0 && <p className="mt-4 text-sm text-muted-foreground">No reminders yet.</p>}
        <ul className="mt-3 divide-y divide-border">
          {reminders?.map(({ id, ...row }) => (
            <li key={id} className="py-3">
              <p className="font-semibold">{row.title}</p>
              <p className="text-sm text-muted-foreground">{row.dismissed ? "Dismissed" : Date.parse(row.due_at) <= clock ? "Due now" : "Scheduled"} · {displayTime(row.due_at, zone)}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" className={secondary} onClick={() => setReminder({ id, ...row })}>Edit reminder</button>
                <button type="button" className={secondary} disabled={busy} onClick={() => void run(
                  () => productivityApi("reminders", { id }, { ...row, dismissed: !row.dismissed }),
                  row.dismissed ? "Reminder reopened." : "Reminder dismissed.",
                )}>{row.dismissed ? "Reopen reminder" : "Dismiss"}</button>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
