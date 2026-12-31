import os
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from celery.contrib.testing.worker import start_worker
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.main import create_app
from app.meeting_models import MeetingSource
from app.meeting_processing import MeetingProcessor, artifact_path, extract, text_lines
from app.productivity_models import Reminder, Task
from app.provision import provision_member
from app.settings import Settings

SCRIPT = """Discussion: Review the quarterly budget.
Decision: Keep the existing budget.
Action: Send the project report; owner: Riya; due: 2032-02-15.
We will prepare a revised agenda tomorrow.
"""

RESTART_FIXTURE = """
import sys
import time
from uuid import UUID
from sqlalchemy import create_engine
from app.meeting_processing import MeetingProcessor
from app.settings import Settings
settings = Settings()
class Interrupted(MeetingProcessor):
    def read_source(self, source):
        while True:
            time.sleep(1)
Interrupted(create_engine(str(settings.database_url)), settings).process(UUID(sys.argv[1]))
"""


def test_extraction_preserves_source_positions_and_explicit_facts():
    raw = text_lines(SCRIPT.encode())
    summary, actions = extract(raw)
    assert summary == {"overview": [1, 2, 3], "discussions": [1], "decisions": [2]}
    assert actions[0] == {
        "line": 3,
        "title": "Send the project report",
        "explicit_owner": "Riya",
        "explicit_due": "2032-02-15.",
    }
    assert actions[1]["explicit_owner"] is None
    assert actions[1]["explicit_due"] is None
    assert (
        extract(text_lines(b"Alice will send the report by Friday."), ["Alice"])[1][0][
            "explicit_owner"
        ]
        == "Alice"
    )
    assert extract(text_lines(b"Budget will remain steady."), ["Alice"])[1] == []


def login(client, email, password, headers):
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            headers=headers,
        ).status_code
        == 204
    )


@pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1", reason="Requires disposable PostgreSQL."
)
def test_meeting_privacy_review_and_restart(tmp_path, monkeypatch):
    settings = Settings(meeting_storage_dir=tmp_path)
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url))
    tag = uuid4().hex[:8]
    password = "meeting-fixture-only"
    owner, peer, outsider = [f"{role}-{tag}@example.test" for role in ("owner", "peer", "outside")]
    origin = {"Origin": settings.frontend_origin}
    plain = {**origin, "Content-Type": "text/plain"}
    broker = os.environ.get("VERIFY_MEETINGS") == "1"
    try:
        with Session(engine) as db:
            for email, slug, role in [
                (owner, f"meet-{tag}", "executive"),
                (peer, f"meet-{tag}", "administrator"),
                (outsider, f"other-{tag}", "administrator"),
            ]:
                provision_member(
                    db,
                    email=email,
                    full_name="Meeting Fixture",
                    slug=slug,
                    workspace_name="Meeting Fixture",
                    role=role,
                    password=password,
                )
            db.commit()

        app = create_app(settings)
        with TestClient(app) as client, TestClient(app) as colleague, TestClient(app) as other:
            assert client.get("/api/v1/meetings").status_code == 401
            for session, email in [(client, owner), (colleague, peer), (other, outsider)]:
                login(session, email, password, origin)
            metadata = {
                "title": "Quarterly budget review",
                "series": "Quarterly budget",
                "held_at": datetime.now(UTC).isoformat(),
                "attendees": ["Riya"],
            }
            created = client.post("/api/v1/meetings", json=metadata, headers=origin)
            assert created.status_code == 201, created.text
            assert created.json()["visibility"] == "private"
            path = "/api/v1/meetings/" + created.json()["id"]
            upload = path + "/sources?kind=transcript"
            assert colleague.get(path).status_code == other.get(path).status_code == 404
            assert colleague.get("/api/v1/meetings?q=Quarterly").json() == []
            assert (
                client.post(
                    upload, content=b"x", headers={"Content-Type": "text/plain"}
                ).status_code
                == 403
            )
            assert client.post(upload, content=b"\x00", headers=plain).status_code == 422
            assert client.post(upload, content=b"a" * 270000, headers=plain).status_code == 413
            assert (
                client.post(
                    path + "/sources?kind=audio",
                    content=b"RIFFxxxxWAVE",
                    headers={
                        **origin,
                        "Content-Type": "audio/wav",
                    },
                ).status_code
                == 422
            )
            assert (
                client.post(
                    path + "/sources?kind=audio&consent=true",
                    content=b"forged",
                    headers={
                        **origin,
                        "Content-Type": "audio/wav",
                    },
                ).status_code
                == 422
            )
            accepted = client.post(upload, content=SCRIPT.encode(), headers=plain)
            assert accepted.status_code == 202, accepted.text
            assert (
                client.post(upload, content=SCRIPT.encode(), headers=plain).json()
                == accepted.json()
            )
            source_id = UUID(accepted.json()["id"])
            assert artifact_path(tmp_path, source_id).read_bytes() == SCRIPT.encode()
            processor = MeetingProcessor(engine, settings)
            # An interrupted process has committed "processing" and still holds the advisory lock.
            if broker:
                child_env = {**os.environ, "MEETING_STORAGE_DIR": str(tmp_path)}
                child = subprocess.Popen(
                    [sys.executable, "-u", "-c", RESTART_FIXTURE, str(source_id)],
                    env=child_env,
                    stdout=subprocess.DEVNULL,
                )
                try:
                    deadline = time.monotonic() + 20
                    while child.poll() is None and time.monotonic() < deadline:
                        if client.get(path).json()["sources"][0]["state"] == "processing":
                            break
                        time.sleep(0.1)
                    assert client.get(path).json()["sources"][0]["state"] == "processing"
                    processor.process(source_id)
                    assert client.get(path).json()["sources"][0]["state"] == "processing"
                finally:
                    if child.poll() is None:
                        child.kill()
                    child.wait(timeout=10)
                from app import meeting_worker

                monkeypatch.setattr(meeting_worker, "processor", lambda: processor)
                with start_worker(meeting_worker.app, perform_ping_check=False, pool="solo"):
                    result = meeting_worker.sweep.apply_async(ignore_result=True)
                    assert result.id
                    for _ in range(100):
                        if client.get(path).json()["sources"][0]["state"] == "ready":
                            break
                        time.sleep(0.1)
            else:
                processor.pending()
            with Session(engine) as db:
                assert db.get(MeetingSource, source_id).attempts == (2 if broker else 1)
            source = client.get(path).json()["sources"][0]
            assert source["state"] == "ready"
            assert source["summary"]["decisions"] == [2]
            assert source["actions"][0]["line"] == 3
            item = path + "/actions/" + source["actions"][0]["id"]
            with Session(engine) as db:
                assert (
                    db.scalar(
                        select(func.count())
                        .select_from(Task)
                        .where(
                            Task.title == f"Reviewed task {tag}",
                        )
                    )
                    == 0
                )

            shared = dict(metadata, visibility="workspace", revision=1)
            proposal = client.post(path, json=shared, headers=origin)
            assert proposal.status_code == 202
            approval = "/api/v1/productivity/approvals/" + proposal.json()["id"] + "/decision"
            assert (
                client.post(approval, json={"decision": "approve"}, headers=origin).status_code
                == 200
            )
            assert client.post(path, json=shared, headers=origin).status_code == 409
            assert colleague.get(path).json()["can_edit"] is False
            assert (
                colleague.get("/api/v1/meetings?q=Quarterly").json()[0]["series"]
                == metadata["series"]
            )
            assert colleague.post(upload, content=SCRIPT.encode(), headers=plain).status_code == 404
            assert other.get(path).status_code == 404

            reminder = datetime.now(UTC) + timedelta(days=1)
            review = {
                "decision": "approve",
                "title": f"Reviewed task {tag}",
                "due_at": (reminder + timedelta(hours=1)).isoformat(),
                "remind_at": reminder.isoformat(),
            }
            assert colleague.post(item, json=review, headers=origin).status_code == 404
            approved = client.post(item, json=review, headers=origin)
            assert approved.status_code == 200, approved.text
            assert approved.json()["task_id"] and approved.json()["reminder_id"]
            assert client.post(item, json=review, headers=origin).json() == approved.json()
            assert client.post(item, json={"decision": "reject"}, headers=origin).status_code == 409
            assert colleague.get(path).json()["sources"][0]["actions"][0]["task_id"] is None
            task = client.get("/api/v1/productivity/tasks").json()[0]
            updated = {
                key: task[key] for key in ["title", "due_at", "priority", "email_id", "revision"]
            }
            response = client.post(
                "/api/v1/productivity/tasks/" + task["id"],
                json=dict(updated, status="completed"),
                headers=origin,
            )
            assert response.status_code == 200, response.text
            assert client.get(path).json()["sources"][0]["actions"][0]["task_status"] == "completed"
            untouched = path + "/actions/" + source["actions"][1]["id"]
            assert (
                client.post(untouched, json={"decision": "reject"}, headers=origin).json()["status"]
                == "rejected"
            )
            with Session(engine) as db:
                assert (
                    db.scalar(
                        select(func.count()).select_from(Task).where(Task.title == review["title"])
                    )
                    == 1
                )
                assert (
                    db.scalar(
                        select(func.count())
                        .select_from(Reminder)
                        .where(Reminder.title == review["title"])
                    )
                    == 1
                )
    finally:
        engine.dispose()


@pytest.mark.skipif(
    not os.environ.get("PHASE6_AUDIO_FIXTURE"), reason="Set the synthetic meeting WAV fixture."
)
def test_meeting_whisper_source_has_time_evidence(tmp_path):
    from hashlib import sha256

    settings = Settings(meeting_storage_dir=tmp_path)
    data = Path(os.environ["PHASE6_AUDIO_FIXTURE"]).read_bytes()
    source = MeetingSource(
        id=uuid4(),
        kind="audio",
        content_type="audio/wav",
        byte_count=len(data),
        digest=sha256(data).hexdigest(),
    )
    artifact_path(tmp_path, source.id).write_bytes(data)
    processor = MeetingProcessor(create_engine("postgresql+psycopg://localhost"), settings)
    lines, language = processor.read_source(source)
    summary, actions = extract(lines)
    assert language == "en"
    assert summary["decisions"] and actions, lines
    assert all(line["start_seconds"] >= 0 for line in lines)
    assert "existing budget" in " ".join(line["text"] for line in lines).casefold()
