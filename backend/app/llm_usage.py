"""Reserve capacity durably before sending any request to a model."""

from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.audit import audit, correlation
from app.models import LLMUsage
from app.settings import Settings


@dataclass(frozen=True)
class InferenceScope:
    engine: Engine
    workspace: UUID
    actor: UUID
    correlation_id: UUID | None


scope: ContextVar[InferenceScope | None] = ContextVar("inference_scope", default=None)


def calls_since(provider: str, since: datetime):
    return LLMUsage.provider == provider, LLMUsage.created_at >= since


def reserve(
    context: InferenceScope,
    settings: Settings,
    provider: str,
    estimate: int,
    mode: str,
    purpose: str,
):
    now = datetime.now(UTC)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    with Session(context.engine) as db, db.begin():
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": "assistant-llm:" + provider},
        )
        total, accounted = db.execute(
            select(
                func.count(),
                func.coalesce(
                    func.sum(
                        func.coalesce(
                            LLMUsage.input_tokens + LLMUsage.output_tokens, LLMUsage.reserved_tokens
                        )
                    ),
                    0,
                ),
            ).where(*calls_since(provider, midnight))
        ).one()
        recent = db.scalar(
            select(func.count())
            .select_from(LLMUsage)
            .where(*calls_since(provider, now - timedelta(minutes=1)))
        )
        if (
            total >= settings.llm_daily_calls
            or recent >= settings.llm_calls_per_minute
            or accounted + estimate > settings.llm_daily_tokens
        ):
            audit(
                db,
                context.workspace,
                context.actor,
                "model_budget_denied",
                actor_type="assistant",
                category="assistant",
                status="denied",
                application=provider,
                mode=mode,
                correlation_id=context.correlation_id,
                error_code="model_budget",
            )
            return None
        key = uuid4()
        db.add(
            LLMUsage(
                id=key,
                workspace_id=context.workspace,
                actor_id=context.actor,
                provider=provider,
                reserved_tokens=estimate,
                status="attempted",
                created_at=now,
            )
        )
        audit(
            db,
            context.workspace,
            context.actor,
            f"model_{purpose}_requested",
            actor_type="assistant",
            category="assistant",
            status="attempted",
            application=provider,
            mode=mode,
            resource_id=key,
            correlation_id=context.correlation_id,
        )
        return key


def settle(
    context: InferenceScope,
    key: UUID,
    mode: str,
    status: str,
    usage: tuple[int, int] | None,
    error: str | None,
    purpose: str,
):
    with Session(context.engine) as db, db.begin():
        row = db.get(LLMUsage, key, with_for_update=True)
        row.status = status
        if usage is not None:
            row.input_tokens, row.output_tokens = usage
        audit(
            db,
            context.workspace,
            context.actor,
            f"model_{purpose}_response",
            actor_type="assistant",
            category="assistant",
            status=status,
            application=row.provider,
            mode=mode,
            resource_id=key,
            correlation_id=context.correlation_id,
            error_code=error,
        )


def usage_report(db, workspace, actor):
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    rows = db.execute(
        select(
            LLMUsage.provider,
            func.count().label("requests"),
            func.count().filter(LLMUsage.input_tokens.is_(None)).label("unconfirmed_requests"),
            func.coalesce(func.sum(LLMUsage.input_tokens), 0).label("input_tokens"),
            func.coalesce(func.sum(LLMUsage.output_tokens), 0).label("output_tokens"),
        )
        .where(
            LLMUsage.workspace_id == workspace,
            LLMUsage.actor_id == actor,
            LLMUsage.created_at >= midnight,
        )
        .group_by(LLMUsage.provider)
    )
    return {"period": "today_utc", "providers": [dict(row) for row in rows.mappings()]}


def inference_scope(db, identity):
    engine = db.get_bind()
    if not isinstance(engine, Engine):
        raise HTTPException(503, "Model accounting is unavailable.")
    return InferenceScope(engine, identity.workspace.id, identity.user.id, correlation.get())
