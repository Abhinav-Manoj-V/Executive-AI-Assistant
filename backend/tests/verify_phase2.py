"""Run the localhost Phase 2 acceptance suite in a disposable PostgreSQL database."""

import os
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4

import httpx
import psycopg
from psycopg import sql
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.models import WorkspaceMembership
from app.productivity_models import CalendarEvent, Reminder
from app.provision import provision_member
from app.settings import BACKEND_ROOT, PROJECT_ROOT, Settings

API_SERVER = """
import sys
import threading
import uvicorn
from app.main import app

if __import__("os").environ.get("VERIFY_INTEGRATIONS") == "1":
    from tests.integration_browser import integration_app
    app = integration_app()

server = uvicorn.Server(uvicorn.Config(
    app, host="127.0.0.1", port=int(sys.argv[1]), access_log=False,
))

def stop_on_eof():
    sys.stdin.read()
    server.should_exit = True

threading.Thread(target=stop_on_eof, daemon=True).start()
server.run()
"""

MEETING_SERVER = """
import sys
import threading
from celery.beat import Scheduler
from celery.contrib.testing.worker import start_worker
from app.meeting_worker import app

stop = threading.Event()
def stop_on_eof():
    sys.stdin.read()
    stop.set()

threading.Thread(target=stop_on_eof, daemon=True).start()
with start_worker(app, perform_ping_check=False, pool="solo"):
    scheduler = Scheduler(app=app)
    while not stop.is_set():
        stop.wait(max(0.1, min(1, scheduler.tick())))
"""

NEXT_SERVER = """
process.stdin.resume();
process.stdin.once("end", () => process.exit(0));
process.argv.splice(1, 0, "next");
require("./node_modules/next/dist/bin/next");
"""


def port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_until_available(url: str, process: subprocess.Popen) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError):
            time.sleep(0.2)
    raise RuntimeError(f"Local service did not become ready at {url}")


def seed(url: str, password: str) -> None:
    engine = create_engine(url, hide_parameters=True)
    try:
        with Session(engine) as db:
            for browser in ("chromium", "mobile"):
                admin_email = f"e2e-{browser}@example.test"
                provision_member(
                    db,
                    email=admin_email,
                    full_name="Browser Administrator",
                    slug=f"a-operations-{browser}",
                    workspace_name=f"Operations {browser}",
                    role="administrator",
                    password=password,
                )
                provision_member(
                    db,
                    email=f"member-{browser}@example.test",
                    full_name="Browser Executive",
                    slug=f"a-operations-{browser}",
                    workspace_name=None,
                    role="executive",
                    password=password,
                )
                provision_member(
                    db,
                    email=admin_email,
                    full_name="Browser Administrator",
                    slug=f"b-research-{browser}",
                    workspace_name=f"Research {browser}",
                    role="executive",
                    password=None,
                )
                provision_member(
                    db,
                    email=f"assistant-{browser}@example.test",
                    full_name="Assistant Administrator",
                    slug=f"assistant-{browser}",
                    workspace_name=f"Assistant {browser}",
                    role="administrator",
                    password=password,
                )
                provision_member(
                    db,
                    email=f"productivity-{browser}@example.test",
                    full_name="Productivity Fixture",
                    slug=f"productivity-{browser}",
                    workspace_name=f"Productivity {browser}",
                    role="executive",
                    password=password,
                )
                if os.environ.get("VERIFY_WORKFLOWS") == "1":
                    workspace = provision_member(
                        db,
                        email=f"workflow-{browser}@example.test",
                        full_name="Workflow Fixture",
                        slug=f"workflow-{browser}",
                        workspace_name=f"Workflow {browser}",
                        role="executive",
                        password=password,
                    )
                    owner = db.scalar(
                        select(WorkspaceMembership.user_id).where(
                            WorkspaceMembership.workspace_id == workspace,
                        )
                    )
                    now = datetime.now(UTC)
                    db.add_all(
                        [
                            CalendarEvent(
                                workspace_id=workspace,
                                owner_id=owner,
                                title="Fixture equipment review",
                                starts_at=now + timedelta(minutes=50),
                                ends_at=now + timedelta(minutes=80),
                                attendees=["fixture@example.test"],
                                all_day=False,
                                cancelled=False,
                                revision=1,
                            ),
                            Reminder(
                                workspace_id=workspace,
                                owner_id=owner,
                                title="Review workflow fixture",
                                due_at=now - timedelta(minutes=10),
                                dismissed=False,
                            ),
                        ]
                    )
            db.commit()
    finally:
        engine.dispose()


def seed_legacy_proposal(dsn: str):
    workspace, user, thread, approval = (uuid4() for _ in range(4))
    with psycopg.connect(dsn) as db:
        db.execute(
            "INSERT INTO workspaces (id, slug, name) VALUES (%s, %s, %s)",
            (workspace, "migration-fixture", "Migration Fixture"),
        )
        db.execute(
            "INSERT INTO users (id, email, full_name) VALUES (%s, %s, %s)",
            (user, "migration@example.test", "Migration Fixture"),
        )
        db.execute(
            "INSERT INTO workspace_memberships (workspace_id, user_id, role) VALUES (%s,%s,%s)",
            (workspace, user, "administrator"),
        )
        db.execute(
            "INSERT INTO login_sessions (token_hash, workspace_id, user_id, expires_at) "
            "VALUES (%s,%s,%s,now() + interval '1 hour')",
            ("0" * 64, workspace, user),
        )
        db.execute(
            "INSERT INTO conversations (id, workspace_id, owner_id, title) VALUES (%s,%s,%s,%s)",
            (thread, workspace, user, "Legacy conversation"),
        )
        db.execute(
            "INSERT INTO action_approvals (id, conversation_id, action, meeting_visibility) "
            "VALUES (%s,%s,'set_meeting_visibility','workspace')",
            (approval, thread),
        )
    return approval, workspace, user


def seed_regression_permissions(db) -> None:
    # Earlier regression fixtures represent pre-authorized demo users.
    # Self-registered workspaces remain empty and exercise the real default-deny behavior.
    from app.capabilities import CAPABILITIES

    names = sql.SQL(", ").join(map(sql.Literal, CAPABILITIES))
    db.execute(
        sql.SQL("""
        CREATE FUNCTION grant_regression_permissions() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO capability_grants (workspace_id, capability, status, version, granted_at)
            SELECT NEW.id, capability, 'granted', 1, now()
            FROM unnest(ARRAY[{}]) AS capability;
            RETURN NEW;
        END;
        $$;
        CREATE TRIGGER regression_permissions AFTER INSERT ON workspaces
        FOR EACH ROW WHEN (NEW.owner_id IS NULL)
        EXECUTE FUNCTION grant_regression_permissions();
    """).format(names)
    )


def run() -> None:
    settings = Settings()
    if settings.database_url is None:
        raise RuntimeError("Configure the local PostgreSQL database before testing.")
    base_url = make_url(str(settings.database_url))
    if base_url.host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Phase 2 verification requires localhost PostgreSQL.")
    control_dsn = base_url.set(drivername="postgresql").render_as_string(hide_password=False)
    name = f"phase2_test_{uuid4().hex}"
    test_url = base_url.set(database=name).render_as_string(hide_password=False)
    api_port, web_port = port(), port()
    while api_port == web_port:
        web_port = port()
    password = token_urlsafe(24)
    test_files = TemporaryDirectory(prefix="executive-meetings-")
    env = {
        **os.environ,
        "DATABASE_URL": test_url,
        "RUN_POSTGRES_TESTS": "1",
        "RUN_IDENTITY_TESTS": "1",
        "AUTH_MODE": "local",
        "ASSISTANT_PROVIDER": "mock",
        "FRONTEND_ORIGIN": f"http://127.0.0.1:{web_port}",
        "FRONTEND_URL": f"http://127.0.0.1:{web_port}",
        "BACKEND_URL": f"http://127.0.0.1:{api_port}",
        "PHASE2_BROWSER_PASSWORD": password,
        "REQUIRE_FULL_READINESS": "1",
        "NEXT_TELEMETRY_DISABLED": "1",
        "MEETING_STORAGE_DIR": test_files.name,
        "MEETING_QUEUE": name,
        "KNOWLEDGE_COLLECTION": name,
        "KNOWLEDGE_OLLAMA_MODEL": "",
    }
    processes: list[subprocess.Popen] = []
    frontend = Path(PROJECT_ROOT, "frontend")

    with psycopg.connect(control_dsn, autocommit=True) as control:
        control.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "20261211_0003"],
                cwd=BACKEND_ROOT,
                env=env,
                check=True,
            )
            fixture_dsn = base_url.set(drivername="postgresql", database=name).render_as_string(
                hide_password=False
            )
            approval_id, workspace, user = seed_legacy_proposal(fixture_dsn)
            for command in (
                ["alembic", "upgrade", "head"],
                ["alembic", "check"],
            ):
                subprocess.run(
                    [sys.executable, "-m", *command], cwd=BACKEND_ROOT, env=env, check=True
                )
            with psycopg.connect(fixture_dsn) as db:
                seed_regression_permissions(db)
            subprocess.run(
                [sys.executable, "-m", "pytest", "-q"], cwd=BACKEND_ROOT, env=env, check=True
            )
            with psycopg.connect(fixture_dsn) as db:
                legacy = db.execute(
                    "SELECT workspace_id, owner_id, payload FROM action_approvals WHERE id=%s",
                    (approval_id,),
                ).fetchone()
                assert legacy == (workspace, user, {"meeting_visibility": "workspace"})
                legacy_identity = db.execute(
                    "SELECT u.setup_pending, u.credential_version, ls.credential_version, "
                    "w.owner_id, wm.role "
                    "FROM login_sessions ls "
                    "JOIN users u ON u.id=ls.user_id "
                    "JOIN workspaces w ON w.id=ls.workspace_id "
                    "JOIN workspace_memberships wm ON wm.workspace_id=w.id AND wm.user_id=u.id "
                    "WHERE ls.token_hash=%s",
                    ("0" * 64,),
                ).fetchone()
                assert legacy_identity == (False, 0, 0, None, "administrator")
            seed(test_url, password)
            processes.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-c",
                        API_SERVER,
                        str(api_port),
                    ],
                    cwd=BACKEND_ROOT,
                    env=env,
                    stdin=subprocess.PIPE,
                )
            )
            wait_until_available(env["BACKEND_URL"] + "/health/ready", processes[0])
            processes.append(
                subprocess.Popen(
                    [
                        "node",
                        "-e",
                        NEXT_SERVER,
                        "start",
                        "--hostname",
                        "127.0.0.1",
                        "--port",
                        str(web_port),
                    ],
                    cwd=frontend,
                    env=env,
                    stdin=subprocess.PIPE,
                )
            )
            wait_until_available(env["FRONTEND_URL"] + "/login", processes[1])
            if any(
                env.get(flag) == "1"
                for flag in ("VERIFY_MEETINGS", "VERIFY_KNOWLEDGE", "VERIFY_WORKFLOWS")
            ):
                processes.append(
                    subprocess.Popen(
                        [sys.executable, "-u", "-c", MEETING_SERVER],
                        cwd=BACKEND_ROOT,
                        env=env,
                        stdin=subprocess.PIPE,
                    )
                )
            subprocess.run(
                [
                    "node",
                    "node_modules/@playwright/test/cli.js",
                    "test",
                    "--workers=1" if env.get("PHASE5_AUDIO_FIXTURE") else "--workers=2",
                ],
                cwd=frontend,
                env=env,
                check=True,
            )
        finally:
            try:
                for process in reversed(processes):
                    if process.stdin is not None:
                        process.stdin.close()
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=4)
            finally:
                control.execute(
                    sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
                )
                test_files.cleanup()
                if env.get("VERIFY_KNOWLEDGE") == "1" or env.get("VERIFY_WORKFLOWS") == "1":
                    url = str(settings.qdrant_url).rstrip("/") + "/collections/" + name
                    with httpx.Client(timeout=5, trust_env=False) as client:
                        result = client.delete(url)
                        if result.status_code != 404:
                            result.raise_for_status()


if __name__ == "__main__":
    run()
