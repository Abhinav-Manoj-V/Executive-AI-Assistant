"""Seed and rehearse a fresh synthetic localhost workspace. Provider writes use mock."""

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from time import perf_counter, sleep
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evaluation/results"
LOCAL = ROOT / ".local/demo-workspace"
BASE = "/api/v1"
P = BASE + "/productivity"
W = BASE + "/workflows"
A = BASE + "/assistant"
email = f"executive-demo-{uuid4().hex[:8]}@example.test"
password = "Rehearsal_" + token_urlsafe(22) + "!7"
origin = {"Origin": "http://127.0.0.1:3000"}


def require(response, expected=200):
    if response.status_code != expected:
        raise RuntimeError(
            f"{response.request.url.path} returned {response.status_code}, expected {expected}"
        )
    return response.json() if response.content else None


def wait_for(read, accepted, description):
    deadline = perf_counter() + 75
    while perf_counter() < deadline:
        value = read()
        if accepted(value):
            return value
        sleep(0.4)
    raise TimeoutError(description)


def save(rows, path):
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(
            output, fieldnames=list(dict.fromkeys(key for row in rows for key in row))
        )
        writer.writeheader()
        writer.writerows(rows)


def run():
    RESULTS.mkdir(parents=True, exist_ok=True)
    LOCAL.mkdir(parents=True, exist_ok=True)
    rows, performance = [], []
    now = datetime.now(UTC)

    def record(name, start):
        rows.append(
            {
                "check": name,
                "result": "pass",
                "elapsed_ms": round((perf_counter() - start) * 1000, 2),
            }
        )

    with httpx.Client(
        base_url="http://127.0.0.1:8000", headers=origin, trust_env=False, timeout=85
    ) as api:

        def send(path, body, code=200):
            return require(api.post(path, json=body), code)

        def read(path):
            return require(api.get(path))

        start = perf_counter()
        require(
            api.post(
                BASE + "/auth/register",
                json={
                    "full_name": "Synthetic Executive Demo",
                    "email": email,
                    "password": password,
                    "password_confirmation": password,
                },
            ),
            201,
        )
        (LOCAL / "account.json").write_text(
            json.dumps({"email": email, "password": password}), encoding="utf-8"
        )
        require(
            api.post(BASE + "/auth/login", json={"email": email, "password": password}),
            204,
        )
        for step in (1, 2, 3):
            send(BASE + "/onboarding/step", {"step": step})
        workspace = read(BASE + "/dashboard")["active_workspace"]["id"]
        send(BASE + "/applications/gmail/mock", {"workspace_id": workspace})
        send(BASE + "/applications/google_calendar/mock", {"workspace_id": workspace})
        record(
            "Registration, personal workspace, onboarding and mock connections", start
        )

        def chat(prompt):
            return send(
                f"{A}/conversations/{conversation}/messages",
                {"content": prompt, "provider": "mock", "request_id": str(uuid4())},
            )

        start = perf_counter()
        conversation = send(A + "/conversations", {}, 201)["id"]
        blocked = chat("Show inbox")
        assert "permission" in blocked["messages"][-1]["content"].casefold()
        for key in (
            "automation",
            "mail_read",
            "mail_send",
            "calendar_read",
            "calendar_write",
            "tasks",
            "meetings",
            "knowledge",
        ):
            send(
                BASE + "/permissions/" + key,
                {"decision": "grant", "workspace_id": workspace},
            )
        send(P + "/demo", {})
        record(
            "Default-deny access, permission request, grants and seeded productivity fixtures",
            start,
        )

        start = perf_counter()
        event = send(
            P + "/approvals",
            {
                "action": "create_event",
                "title": "Project review meeting",
                "starts_at": (now + timedelta(minutes=55)).isoformat(),
                "ends_at": (now + timedelta(minutes=85)).isoformat(),
                "attendees": ["demo-guest@example.test"],
                "all_day": False,
            },
            201,
        )
        assert (
            send(f"{P}/approvals/{event['id']}/decision", {"decision": "approve"})[
                "status"
            ]
            == "approved"
        )
        assert (
            send(f"{P}/approvals/{event['id']}/decision", {"decision": "approve"})[
                "status"
            ]
            == "approved"
        )
        record("Approved mock calendar creation and repeat decision", start)

        start = perf_counter()
        draft = chat(
            "Find the latest email about project review and draft a professional reply."
        )
        pending = next(row for row in draft["approvals"] if row["status"] == "pending")
        assert (
            send(f"{P}/approvals/{pending['id']}/decision", {"decision": "reject"})[
                "status"
            ]
            == "rejected"
        )
        another = chat("Draft a reply to the latest email about project review.")
        assert any(row["status"] == "pending" for row in another["approvals"])
        record(
            "Contextual draft, rejection and a separate pending demonstration proposal",
            start,
        )

        start = perf_counter()
        doc = require(
            api.post(
                BASE + "/documents/upload",
                params={"kind": "text", "name": "Synthetic project budget.txt"},
                headers={"Content-Type": "text/plain"},
                content=b"The approved synthetic project budget is 48,000 rupees. The project review kept the vendor deadline unchanged.",
            ),
            202,
        )
        wait_for(
            lambda: read(BASE + "/documents"),
            lambda items: any(
                i["id"] == doc["id"] and i["state"] == "ready" for i in items
            ),
            "Document indexing",
        )
        result = send(
            BASE + "/documents/search",
            {"question": "What is the approved synthetic project budget?"},
        )
        assert any(c["document_id"] == doc["id"] for c in result["citations"])
        record("Indexed business document and scoped citation", start)

        start = perf_counter()
        meet = send(
            BASE + "/meetings",
            {
                "title": "Synthetic project review",
                "held_at": now.isoformat(),
                "attendees": ["demo-guest@example.test"],
            },
            201,
        )
        route = BASE + "/meetings/" + meet["id"]
        source = require(
            api.post(
                route + "/sources?kind=transcript",
                headers={"Content-Type": "text/plain"},
                content=b"Decision: The board approved the synthetic project budget.\nAction: Review the vendor quote; owner: Demo Executive; due: tomorrow.\n",
            ),
            202,
        )
        audio = ROOT / ".local/voice-tests/meeting-review.wav"
        if audio.is_file():
            require(
                api.post(
                    route + "/sources?kind=audio&consent=true",
                    headers={"Content-Type": "audio/wav"},
                    content=audio.read_bytes(),
                ),
                202,
            )
        wait_for(
            lambda: read(route),
            lambda value: all(s["state"] == "ready" for s in value["sources"]),
            "Meeting sources",
        )
        post = send(
            W + "/run",
            {"kind": "post", "provider": "mock", "target_id": source["id"]},
            202,
        )
        wait_for(
            lambda: read(W + "/" + post["id"]),
            lambda value: value["status"] == "waiting_review",
            "Post-meeting review checkpoint",
        )
        part = next(s for s in read(route)["sources"] if s["id"] == source["id"])
        action = part["actions"][0]
        send(
            route + f"/actions/{action['id']}",
            {
                "decision": "approve",
                "title": "Review synthetic vendor quote",
                "due_at": (now + timedelta(days=2)).isoformat(),
                "remind_at": (now + timedelta(days=1)).isoformat(),
            },
        )
        record(
            "Meeting audio, transcript, decision and reviewed task/reminder conversion",
            start,
        )

        start = perf_counter()
        event_id = next(
            row["id"]
            for row in read(W + "/options")["prep"]
            if row["label"] == "Project review meeting"
        )
        runs = [
            post,
            send(
                W + "/run",
                {"kind": "prep", "provider": "mock", "target_id": event_id},
                202,
            ),
        ]
        runs += [
            send(W + "/run", {"kind": kind, "provider": "mock"}, 202)
            for kind in ("daily", "reminders")
        ]
        values = [
            wait_for(
                lambda: read(W + "/" + item["id"]),
                lambda value: value["status"] == "completed",
                item["kind"],
            )
            for item in runs
        ]
        post = values[0]
        draft_payload = {
            **post["result"]["draft"],
            "recipient": "demo-recipient@example.test",
        }
        assert (
            send(W + f"/{post['id']}/draft-approval", draft_payload, 202)["status"]
            == "pending"
        )
        assert read(BASE + "/audit")["events"]
        record(
            "All four workflow results, pending follow-up approval and audit trail",
            start,
        )

        with ThreadPoolExecutor(max_workers=3) as pool:
            paths = (W, W + "/notifications", W + "/" + post["id"])
            for sample in range(12):
                for mode in (
                    ("sequential", "concurrent")
                    if sample % 2 == 0
                    else ("concurrent", "sequential")
                ):
                    start = perf_counter()
                    if mode == "sequential":
                        for path in paths:
                            read(path)
                    else:
                        list(pool.map(read, paths))
                    performance.append(
                        {
                            "mode": mode,
                            "sample": sample + 1,
                            "ms": round((perf_counter() - start) * 1000, 2),
                        }
                    )
        require(api.post(BASE + "/auth/logout"), 204)
    save(rows, RESULTS / "demo-rehearsal.csv")
    save(performance, RESULTS / "workflow-poll-timing.csv")
    print(
        f"Rehearsal passed {len(rows)} checks. Credentials are in the ignored .local/demo-workspace directory."
    )


if __name__ == "__main__":
    run()
