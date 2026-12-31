"""Import and publish the local Phase 8 n8n workflows."""

import argparse
import json
import subprocess
import sys
from hashlib import sha256
from secrets import token_urlsafe

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from app.settings import BACKEND_ROOT, PROJECT_ROOT, Settings


def configure() -> list[dict]:
    settings = Settings()
    if settings.database_url is None:
        raise SystemExit("Configure the localhost PostgreSQL database.")
    url = make_url(str(settings.database_url))
    if url.host not in {"127.0.0.1", "localhost", "::1"} or not url.database:
        raise SystemExit("Workflow credentials can only be provisioned for the local database.")
    if url.database.startswith("phase2_test_"):
        raise SystemExit("Use the normal project database for n8n setup.")
    directory = PROJECT_ROOT / ".local" / "workflows"
    directory.mkdir(parents=True, exist_ok=True)
    suffix = sha256(url.database.encode()).hexdigest()[:10]
    role = "executive_n8n_" + suffix
    secret = directory / (role + ".secret")
    if not secret.exists():
        with secret.open("x", encoding="ascii") as file:
            file.write(token_urlsafe(32))
    password = secret.read_text(encoding="ascii").strip()
    if len(password) < 32:
        raise SystemExit("The local workflow queue password file is invalid.")
    admin_url = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(admin_url) as db:
        if not db.execute(
            "SELECT to_regprocedure('public.enqueue_workflow_tick(text)')"
        ).fetchone()[0]:
            raise SystemExit("Apply the Phase 8 migration before provisioning n8n.")
        existing = db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
        if not existing:
            db.execute(
                sql.SQL("CREATE ROLE {} LOGIN NOINHERIT PASSWORD {}").format(
                    sql.Identifier(role),
                    sql.Literal(password),
                )
            )
        db.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier(url.database),
                sql.Identifier(role),
            )
        )
        db.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role)))
        db.execute(
            sql.SQL("GRANT EXECUTE ON FUNCTION public.enqueue_workflow_tick(text) TO {}").format(
                sql.Identifier(role),
            )
        )
    print("Configured the local n8n queue role.", flush=True)
    return [
        {
            "id": "ExecP8QueueCred1",
            "name": "Executive workflow tick queue",
            "type": "postgres",
            "data": {
                "host": "postgres",
                "port": 5432,
                "database": url.database,
                "user": role,
                "password": password,
                "ssl": "disable",
                "sshTunnel": False,
            },
        }
    ]


def docker(*args: str, input_data: bytes | None = None) -> None:
    subprocess.run(["docker", "compose", *args], cwd=PROJECT_ROOT, input=input_data, check=True)


def import_json(command: str, records: list[dict]) -> None:
    statement = (
        "umask 077; file=$(mktemp); trap 'rm -f \"$file\"' EXIT; "
        f'cat > "$file"; n8n {command} --input="$file"'
    )
    docker(
        "exec",
        "-T",
        "-u",
        "node",
        "n8n",
        "sh",
        "-c",
        statement,
        input_data=json.dumps(records).encode("utf-8"),
    )


def install(smoke: bool, publish_only: bool) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_ROOT,
        check=True,
    )
    paths = (PROJECT_ROOT / "infrastructure" / "n8n" / "workflows").glob("*.json")
    definitions = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(paths)]
    if len(definitions) != 4:
        raise SystemExit("Expected four project workflow definitions.")
    if not publish_only:
        import_json("import:credentials", configure())
        import_json("import:workflow", definitions)
    for definition in definitions:
        key = definition["id"]
        docker("exec", "-T", "-u", "node", "n8n", "n8n", "publish:workflow", f"--id={key}")
    if smoke:
        for definition in definitions:
            docker(
                "exec",
                "-T",
                "-u",
                "node",
                "-e",
                "N8N_RUNNERS_BROKER_PORT=5689",
                "n8n",
                "n8n",
                "execute",
                f"--id={definition['id']}",
            )
    print("The four local workflows are imported and published.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--smoke", action="store_true", help="Run each workflow once after publishing."
    )
    cli.add_argument("--publish-only", action="store_true", help="Resume from existing imports.")
    options = cli.parse_args()
    install(options.smoke, options.publish_only)
