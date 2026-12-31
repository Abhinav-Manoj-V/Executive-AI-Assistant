from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.health import ReadinessProbe, migration_heads
from app.main import create_app
from app.settings import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, database_url=None)


def test_liveness_without_dependencies(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


@pytest.mark.parametrize(
    "postgres,n8n,expected_code",
    [
        ("ready", 200, 200),
        ("ready", 503, 503),
        ("unavailable", 200, 503),
    ],
)
def test_readiness_reports_dependency_results(
    settings: Settings, postgres: str, n8n: int, expected_code: int
) -> None:
    def health_response(request: httpx.Request) -> httpx.Response:
        endpoints = {"/readyz": 200, "/healthz/readiness": n8n}
        return httpx.Response(endpoints[request.url.path], request=request)

    app = create_app(settings)
    with (
        TestClient(app) as browser,
        patch.object(ReadinessProbe, "postgres_status", return_value=postgres),
    ):
        original = app.state.readiness_probe.client

        async def mocked_get(url: str) -> httpx.Response:
            return health_response(httpx.Request("GET", url))

        with patch.object(original, "get", side_effect=mocked_get):
            response = browser.get("/health/ready")

    assert response.status_code == expected_code
    assert response.json() == {
        "status": "ready" if expected_code == 200 else "degraded",
        "checks": {
            "postgres": postgres,
            "qdrant": "ready",
            "n8n": "ready" if n8n == 200 else "unavailable",
        },
    }


def test_transport_and_database_failure_are_redacted(settings: Settings) -> None:
    app = create_app(settings)
    with TestClient(app) as client:
        probe = app.state.readiness_probe
        with patch.object(probe.client, "get", side_effect=httpx.ConnectError("private upstream")):
            response = client.get("/health/ready")

    assert response.status_code == 503
    assert set(response.json()["checks"].values()) == {"unavailable"}
    assert "private upstream" not in response.text


def test_workspace_migration_is_the_single_head() -> None:
    assert migration_heads() == {"20261212_0014"}
