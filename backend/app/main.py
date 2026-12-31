from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from starlette.concurrency import run_in_threadpool

from app.account_recovery import router as account_recovery_router
from app.applications_api import router as applications_router
from app.approval_centre import router as approval_centre_router
from app.assistant_api import router as assistant_router
from app.assistant_graph import build_graph
from app.audit import correlation, request_outcomes
from app.audit_api import router as audit_router
from app.capability_api import router as capability_router
from app.health import DEPENDENCY_TIMEOUT, Readiness, ReadinessProbe
from app.identity_api import audit_request_failure, security_log
from app.identity_api import router as identity_router
from app.integration_api import router as integration_router
from app.integration_providers import Providers
from app.knowledge_api import router as knowledge_router
from app.knowledge_index import KnowledgeError
from app.knowledge_service import KnowledgeService
from app.local_speech import LocalSpeech
from app.meeting_api import router as meeting_router
from app.onboarding_api import router as onboarding_router
from app.openai_provider import OllamaProvider, OpenAIProvider
from app.productivity_api import router as productivity_router
from app.settings import Settings
from app.voice_api import router as voice_router
from app.whisper import LocalWhisper
from app.workflow_api import router as workflow_router


def create_app(
    settings: Settings | None = None, *, provider_transport=None, llm_transport=None
) -> FastAPI:
    config = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = (
            create_engine(
                str(config.database_url),
                pool_pre_ping=True,
                pool_timeout=DEPENDENCY_TIMEOUT,
                connect_args={
                    "connect_timeout": int(DEPENDENCY_TIMEOUT),
                    "options": "-c statement_timeout=1500",
                },
                hide_parameters=True,
            )
            if config.database_url is not None
            else None
        )
        try:
            async with httpx.AsyncClient(timeout=DEPENDENCY_TIMEOUT, trust_env=False) as client:
                app.state.engine = engine
                app.state.settings = config
                app.state.providers = Providers(config, provider_transport)
                adapter = {"openai": OpenAIProvider, "ollama": OllamaProvider}.get(
                    config.assistant_provider
                )
                app.state.model = adapter(config, llm_transport) if adapter else None
                app.state.hosted_graph = build_graph(app.state.model) if adapter else None
                app.state.transcriber = LocalWhisper(
                    config.whisper_model_dir, config.whisper_language
                )
                app.state.local_speech = LocalSpeech()
                app.state.knowledge = KnowledgeService(config)
                app.state.readiness_probe = ReadinessProbe(config, engine, client)
                yield
        finally:
            if engine is not None:
                engine.dispose()

    app = FastAPI(title="Executive AI Assistant", version="0.1.0", lifespan=lifespan)

    app.include_router(identity_router)
    app.include_router(audit_router)
    app.include_router(onboarding_router)
    app.include_router(account_recovery_router)
    app.include_router(integration_router)
    app.include_router(applications_router)
    app.include_router(assistant_router)
    app.include_router(capability_router)
    app.include_router(approval_centre_router)
    app.include_router(productivity_router)
    app.include_router(voice_router)
    app.include_router(meeting_router)
    app.include_router(knowledge_router)
    app.include_router(workflow_router)

    @app.middleware("http")
    async def prohibit_identity_cache(request: Request, call_next):
        if not request.url.path.startswith("/api/v1/"):
            return await call_next(request)
        key = uuid4()
        stamp = correlation.set(key)
        recorded: set[str] = set()
        outcomes = request_outcomes.set(recorded)
        try:
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Correlation-ID"] = str(key)
            if response.status_code >= 400:
                await run_in_threadpool(
                    audit_request_failure, request, response.status_code, recorded
                )
            if request.url.path == "/api/v1/auth/register" and response.status_code >= 400:
                security_log.warning("registration_rejected status=%s", response.status_code)
            return response
        except Exception:
            await run_in_threadpool(audit_request_failure, request, 500, recorded)
            raise
        finally:
            request_outcomes.reset(outcomes)
            correlation.reset(stamp)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Check the submitted values."}, status_code=422)

    @app.exception_handler(KnowledgeError)
    async def knowledge_error(request: Request, exc: KnowledgeError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.exception_handler(OperationalError)
    async def database_unavailable(request: Request, exc: OperationalError) -> JSONResponse:
        return JSONResponse({"detail": "Database is unavailable."}, status_code=503)

    @app.get("/health/live")
    async def live() -> dict[str, Literal["alive"]]:
        return {"status": "alive"}

    @app.get(
        "/health/ready",
        response_model=Readiness,
        responses={503: {"model": Readiness, "description": "A dependency is unavailable"}},
    )
    async def ready(request: Request, response: Response) -> Readiness:
        probe: ReadinessProbe = request.app.state.readiness_probe
        report = await probe.inspect()
        if report.status == "degraded":
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return report

    return app


app = create_app()
