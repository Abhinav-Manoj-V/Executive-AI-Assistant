import asyncio
from typing import Literal

import httpx
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.settings import BACKEND_ROOT, Settings

ServiceStatus = Literal["ready", "unavailable"]
ReadinessStatus = Literal["ready", "degraded"]

DEPENDENCY_TIMEOUT = 2.0


class ServiceChecks(BaseModel):
    postgres: ServiceStatus
    qdrant: ServiceStatus
    n8n: ServiceStatus


class Readiness(BaseModel):
    status: ReadinessStatus
    checks: ServiceChecks


def migration_heads() -> set[str]:
    config = Config()
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    return set(ScriptDirectory.from_config(config).get_heads())


class ReadinessProbe:
    def __init__(
        self,
        settings: Settings,
        engine: Engine | None,
        client: httpx.AsyncClient,
    ) -> None:
        self.settings = settings
        self.engine = engine
        self.client = client
        self.expected_heads = migration_heads()

    def has_current_schema(self) -> bool:
        if self.engine is None:
            return False
        with self.engine.connect() as connection:
            revisions = connection.execute(text("SELECT version_num FROM alembic_version"))
            return set(revisions.scalars()) == self.expected_heads

    async def postgres_status(self) -> ServiceStatus:
        try:
            # Psycopg async connections do not support the default Windows event loop.
            async with asyncio.timeout(DEPENDENCY_TIMEOUT):
                current = await asyncio.to_thread(self.has_current_schema)
                return "ready" if current else "unavailable"
        except (TimeoutError, SQLAlchemyError):
            return "unavailable"

    async def http_status(self, base_url: str, health_path: str) -> ServiceStatus:
        try:
            async with asyncio.timeout(DEPENDENCY_TIMEOUT):
                response = await self.client.get(f"{base_url.rstrip('/')}{health_path}")
                return "ready" if response.status_code == 200 else "unavailable"
        except (TimeoutError, httpx.HTTPError):
            return "unavailable"

    async def inspect(self) -> Readiness:
        postgres, qdrant, n8n = await asyncio.gather(
            self.postgres_status(),
            self.http_status(str(self.settings.qdrant_url), "/readyz"),
            self.http_status(str(self.settings.n8n_url), "/healthz/readiness"),
        )
        ready = postgres == qdrant == n8n == "ready"
        return Readiness(
            status="ready" if ready else "degraded",
            checks=ServiceChecks(postgres=postgres, qdrant=qdrant, n8n=n8n),
        )
