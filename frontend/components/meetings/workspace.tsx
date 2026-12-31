"use client";

import { CalendarDays, LockKeyhole, Plus, Search, UsersRound } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { MeetingForm, button, input, panel, primary } from "@/components/meetings/meeting-form";
import { SourceReview, SourceUpload } from "@/components/meetings/sources";
import { explain, meetingApi, type Meeting, type MeetingDetail } from "@/lib/meetings";

export function MeetingsWorkspace({ initial, visibility, timezone }: {
  initial?: string; visibility: Meeting["visibility"]; timezone: string;
}) {
  const [meetings, setMeetings] = useState<Meeting[]>([]);
  const [selected, setSelected] = useState(initial ?? "");
  const [detail, setDetail] = useState<MeetingDetail | null>(null);
  const [draftQuery, setDraftQuery] = useState("");
  const [query, setQuery] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [listError, setListError] = useState("");
  const [detailError, setDetailError] = useState("");
  const [listReady, setListReady] = useState(false);
  const [form, setForm] = useState<"new" | "edit" | null>(null);
  const current = detail?.id === selected ? detail : null;
  const pending = current?.sources.some((source) => source.state === "queued" || source.state === "processing") ?? false;
  const date = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: timezone });

  useEffect(() => {
    let ignore = false;
    meetingApi<Meeting[]>({ q: query }).then(
      (rows) => { if (!ignore) { setMeetings(rows); setListError(""); setListReady(true); } },
      (failure) => { if (!ignore) { setListError(explain(failure)); setListReady(true); } },
    );
    return () => { ignore = true; };
  }, [query, refresh]);

  useEffect(() => {
    if (!selected) return;
    let ignore = false;
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const row = await meetingApi<MeetingDetail>({ meeting: selected });
        if (!ignore) { setDetail(row); setDetailError(""); }
      } catch (failure) {
        if (!ignore) setDetailError(explain(failure));
      } finally {
        loading = false;
      }
    }
    void load();
    const timer = pending ? window.setInterval(() => void load(), 2500) : undefined;
    return () => { ignore = true; if (timer) window.clearInterval(timer); };
  }, [selected, pending, refresh]);

  function refreshRecords() {
    setRefresh((value) => value + 1);
  }

  function select(meeting: string) {
    const url = new URL(window.location.href);
    url.searchParams.set("meeting", meeting);
    url.hash = "";
    window.history.replaceState(null, "", url);
    setSelected(meeting);
    setDetailError("");
    setForm(null);
  }

  function saved(row: Meeting) {
    select(row.id);
    refreshRecords();
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery(draftQuery.trim());
  }

  return (
    <>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Meetings</h1>
          <p className="mt-1 text-sm text-muted-foreground">Keep meeting records and review source-linked decisions and follow-ups.</p>
        </div>
        <button className={primary} type="button" onClick={() => setForm("new")}><Plus size={17} aria-hidden /> New meeting</button>
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-[17rem_minmax(0,1fr)]">
        <aside className={panel + " space-y-3"} aria-label="Meeting history">
          <h2 className="font-semibold">Meeting history</h2>
          <form className="flex items-end gap-2" onSubmit={search}>
            <label className="min-w-0 flex-1 text-xs font-medium">Search by title or series
              <input className={input} value={draftQuery} maxLength={160} onChange={(event) => setDraftQuery(event.target.value)} />
            </label>
            <button type="submit" className={button} aria-label="Search meetings"><Search size={16} aria-hidden /></button>
          </form>
          {listError && <p role="alert" className="text-sm text-red-700">{listError}</p>}
          {!listReady && <p role="status" className="text-sm text-muted-foreground">Loading meetings…</p>}
          {listReady && !listError && !meetings.length && <p className="text-sm text-muted-foreground">{query ? "No matching meetings." : "No meetings yet."}</p>}
          <ul className="max-h-96 space-y-1 overflow-auto">
            {meetings.map((meeting) => (
              <li key={meeting.id}>
                <button type="button" aria-pressed={selected === meeting.id} className={"w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-[#eff5f1] " + (selected === meeting.id ? "bg-[#e5f1ea]" : "")} onClick={() => select(meeting.id)}>
                  <span className="block break-words font-medium">{meeting.title}</span>
                  <span className="block text-xs text-muted-foreground">{date.format(new Date(meeting.held_at))}{meeting.series ? " · " + meeting.series : ""}</span>
                </button>
              </li>
            ))}
          </ul>
        </aside>
        <div className="grid min-w-0 gap-4">
          {form === "new" && <MeetingForm key="new" visibility={visibility} saved={saved} cancel={() => setForm(null)} />}
          {form === "edit" && current && <MeetingForm key={current.id + "-" + current.revision} meeting={current} visibility={visibility} saved={saved} cancel={() => setForm(null)} />}
          {!form && !selected && <p className={panel + " text-sm text-muted-foreground"}>Choose a meeting or create one to get started.</p>}
          {!form && selected && !current && !detailError && <p role="status" className={panel}>Loading meeting…</p>}
          {!form && selected && detailError && <p role="alert" className={panel + " text-red-700"}>{detailError}</p>}
          {!form && current && !detailError && (
            <>
              <section className={panel}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <h2 className="break-words text-xl font-semibold">{current.title}</h2>
                  {current.can_edit && <button type="button" className={button} onClick={() => setForm("edit")}>Edit meeting</button>}
                </div>
                <div className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-sm text-muted-foreground">
                  <span className="inline-flex items-center gap-1.5"><CalendarDays size={16} aria-hidden /> {date.format(new Date(current.held_at))}</span>
                  <span className="inline-flex items-center gap-1.5">{current.visibility === "private" ? <LockKeyhole size={16} aria-hidden /> : <UsersRound size={16} aria-hidden />}{current.visibility === "private" ? "Private" : "Workspace members"}</span>
                </div>
                {current.series && <p className="mt-3 break-words text-sm">Series · {current.series}</p>}
                {current.attendees.length > 0 && <p className="mt-2 break-words text-sm">Attendees · {current.attendees.join(", ")}</p>}
              </section>
              {current.can_edit && <SourceUpload key={current.id} meeting={current.id} refreshed={refreshRecords} />}
              {current.sources.map((source) => <SourceReview key={source.id} source={source} meeting={current.id} canEdit={current.can_edit} refreshed={refreshRecords} />)}
            </>
          )}
        </div>
      </div>
    </>
  );
}
