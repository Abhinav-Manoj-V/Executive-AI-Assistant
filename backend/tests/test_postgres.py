import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text

from app.health import migration_heads
from app.main import create_app
from app.models import Workspace
from app.settings import Settings


@pytest.mark.skipif(
    os.environ.get("RUN_POSTGRES_TESTS") != "1",
    reason="Set RUN_POSTGRES_TESTS=1 for the migrated local PostgreSQL database.",
)
def test_workspace_schema_on_postgres() -> None:
    config = Settings()
    assert config.database_url is not None, "Set DATABASE_URL for the local database."
    engine = create_engine(str(config.database_url), connect_args={"connect_timeout": 3})
    row_id = uuid4()
    workspaces = Workspace.__table__
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                revisions = connection.execute(text("SELECT version_num FROM alembic_version"))
                assert set(revisions.scalars()) == migration_heads()
                connection.execute(
                    workspaces.insert().values(id=row_id, slug=f"phase1-{row_id}", name="Test")
                )
                row = connection.execute(
                    select(workspaces.c.name, workspaces.c.created_at).where(
                        workspaces.c.id == row_id
                    )
                ).one()
                assert row.name == "Test"
                assert row.created_at is not None
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


@pytest.mark.skipif(
    os.environ.get("RUN_POSTGRES_TESTS") != "1",
    reason="Set RUN_POSTGRES_TESTS=1 for the migrated local PostgreSQL database.",
)
def test_readiness_probes_postgres_on_the_application_event_loop() -> None:
    with TestClient(create_app()) as client:
        report = client.get("/health/ready")
    assert report.json()["checks"]["postgres"] == "ready"
