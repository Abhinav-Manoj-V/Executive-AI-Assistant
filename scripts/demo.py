"""Supervise the localhost demonstration from a Windows batch launcher."""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
LOGS = ROOT / ".local" / "demo-batch"
NEXT = FRONTEND / "node_modules" / "next" / "dist" / "bin" / "next"
HTTP = build_opener(ProxyHandler({}))
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def health():
    with HTTP.open("http://127.0.0.1:8000/health/ready", timeout=3) as response:
        if json.load(response).get("status") != "ready":
            raise RuntimeError("The backend reports a dependency is not ready.")
    with HTTP.open("http://127.0.0.1:3000/login", timeout=3) as response:
        if response.status != 200:
            raise RuntimeError("The login page is not ready.")


def wait_ready(wait, processes=()):
    deadline = time.monotonic() + wait
    while True:
        check_processes(processes)
        try:
            health()
            return
        except (OSError, ValueError, RuntimeError) as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    f"Project 2 is not ready. See {LOGS} or /status."
                ) from exc
        time.sleep(0.4)


def check_processes(processes):
    for name, process in processes:
        status = process.poll()
        if status is not None:
            raise RuntimeError(
                f"{name} exited with status {status}. See {LOGS / (name + '.log')}."
            )


def stop_process(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill.exe", "/pid", str(process.pid), "/t", "/f"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=HIDDEN,
            check=False,
        )
    else:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def start(args):
    if not (ROOT / ".env").is_file() or not NEXT.is_file():
        raise RuntimeError(
            "Set up the root .env and locked dependencies first. See README.md."
        )
    for port in (3000, 8000):
        with socket.socket() as probe:
            probe.settimeout(1)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                raise RuntimeError(
                    f"Port {port} already has a listener. Identify it before starting the demo."
                )
    node = shutil.which("node.exe")
    if not node:
        raise RuntimeError("Node.js is unavailable on PATH.")
    if not args.reuse_infrastructure:
        subprocess.run(
            ["docker.exe", "compose", "--profile", "meetings", "up", "-d", "--wait"],
            cwd=ROOT,
            check=True,
        )
    env = {
        **os.environ,
        "ASSISTANT_PROVIDER": "mock" if args.mock else "ollama",
        "WORKFLOW_PROVIDER": "mock",
        "BACKEND_URL": "http://127.0.0.1:8000",
    }

    sys.path.insert(0, str(BACKEND))
    from app.download_whisper import MODEL_FILES
    from app.settings import Settings

    settings = Settings(assistant_provider=env["ASSISTANT_PROVIDER"])
    if settings.database_url is None:
        raise RuntimeError("Set DATABASE_URL in the root .env. See README.md.")
    database = settings.database_url.hosts()[0]
    try:
        with socket.create_connection(
            (database["host"], database["port"] or 5432), timeout=3
        ):
            pass
    except OSError as exc:
        raise RuntimeError(
            "Project 2 PostgreSQL is unreachable. Start Compose or omit --reuse-infrastructure."
        ) from exc
    for path, files in (
        (settings.whisper_model_dir, MODEL_FILES),
        (settings.embedding_model_dir, ("model.onnx", "tokenizer.json")),
    ):
        if any(not (path / name).is_file() for name in files):
            raise RuntimeError(f"Cache the local model files in {path}. See README.md.")
    if not args.mock:
        try:
            with HTTP.open(
                settings.llm_ollama_url + "/api/tags", timeout=5
            ) as response:
                models = {model["name"] for model in json.load(response)["models"]}
        except (OSError, ValueError, KeyError) as exc:
            raise RuntimeError(
                "Local Ollama is unavailable. Start it or pass --mock."
            ) from exc
        if settings.llm_ollama_model not in models:
            raise RuntimeError(
                f"Load {settings.llm_ollama_model} in local Ollama or pass --mock."
            )

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env=env,
        check=True,
    )
    if args.build or not (FRONTEND / ".next" / "BUILD_ID").is_file():
        subprocess.run(
            ["cmd.exe", "/d", "/c", "npm.cmd", "run", "build"],
            cwd=FRONTEND,
            env=env,
            check=True,
        )

    LOGS.mkdir(parents=True, exist_ok=True)
    services = [
        (
            "api",
            BACKEND,
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
                "--no-access-log",
            ],
        ),
        ("worker", BACKEND, [sys.executable, "-u", "-m", "app.meeting_worker"]),
        (
            "frontend",
            FRONTEND,
            [node, str(NEXT), "start", "--hostname", "127.0.0.1", "--port", "3000"],
        ),
    ]
    with ExitStack() as stack:
        processes = []
        for name, directory, command in services:
            with (LOGS / (name + ".log")).open("w", encoding="utf-8") as log:
                process = subprocess.Popen(
                    command,
                    cwd=directory,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=HIDDEN,
                )
            stack.callback(stop_process, process)
            processes.append((name, process))
        wait_ready(45, processes)
        print("Project 2 is ready at http://127.0.0.1:3000", flush=True)
        print(
            "Keep this terminal open. Press Ctrl+C to stop the app processes.",
            flush=True,
        )
        while True:
            time.sleep(1)
            check_processes(processes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    launch = commands.add_parser("start")
    launch.add_argument("--mock", "-Mock", action="store_true")
    launch.add_argument(
        "--reuse-infrastructure", "-ReuseInfrastructure", action="store_true"
    )
    launch.add_argument("--build", "-Build", action="store_true")
    check = commands.add_parser("health")
    check.add_argument(
        "--wait", default=0, type=int, choices=range(121), metavar="SECONDS"
    )
    args = parser.parse_args()
    try:
        if args.action == "start":
            start(args)
        else:
            wait_ready(args.wait)
            print(
                "FastAPI, PostgreSQL, Qdrant, n8n and the Next.js login page are ready."
            )
    except KeyboardInterrupt:
        print("\nDemo app processes stopped.")
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"Project 2: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
