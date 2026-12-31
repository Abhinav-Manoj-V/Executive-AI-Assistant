import csv
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from html import escape
from io import StringIO
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.audit import (
    ACTORS,
    ADMIN_CATEGORIES,
    APPLICATIONS,
    CATEGORIES,
    ERRORS,
    STATUSES,
    category_expression,
    classification,
    status_expression,
)
from app.capabilities import LIFETIME
from app.identity_api import CurrentIdentity, Db, Identity
from app.integration_models import LiveApproval
from app.models import ActionApproval, AuditEvent

router = APIRouter(prefix="/api/v1/audit")
Period = Literal["today", "yesterday", "7days", "30days", "custom"]
REPORT_LIMIT = 10000


class Filters(BaseModel):
    period: Period = "today"
    start: date | None = None
    end: date | None = None
    application: str | None = Field(default=None, max_length=32)
    category: str | None = Field(default=None, max_length=24)
    status: str | None = Field(default=None, max_length=16)
    actor: str | None = Field(default=None, max_length=16)
    page: int = Field(default=1, ge=1, le=1000)


AuditFilters = Annotated[Filters, Query()]


def visibility(identity: Identity):
    rules = [AuditEvent.workspace_id == identity.workspace.id]
    if identity.member.role == "executive":
        if identity.workspace.owner_id != identity.user.id:
            rules.append(AuditEvent.actor_id == identity.user.id)
    elif identity.member.role == "administrator":
        rules.append(category_expression().in_(ADMIN_CATEGORIES))
    else:
        raise HTTPException(403, "Audit access is restricted to authorized workspace roles.")
    return rules


def bounds(filters: Filters, now: datetime, tz: ZoneInfo):
    day = now.astimezone(tz).date()
    if filters.period == "custom":
        start, end = filters.start, filters.end
        if (
            not start
            or not end
            or start > end
            or start.year < 1900
            or end.year > 9998
            or (end - start).days > 365
        ):
            raise HTTPException(422, "Select a valid date range of up to 366 days.")
    else:
        end = day - timedelta(days=filters.period == "yesterday")
        start = end - timedelta(days={"7days": 6, "30days": 29}.get(filters.period, 0))
    return (
        datetime.combine(start, time.min, tzinfo=tz).astimezone(UTC),
        datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC),
    )


def criteria(identity: Identity, filters: Filters, now: datetime, tz: ZoneInfo):
    start, end = bounds(filters, now, tz)
    rules = [*visibility(identity), AuditEvent.created_at >= start, AuditEvent.created_at < end]
    for value, options, field in (
        (filters.actor, ACTORS, func.coalesce(AuditEvent.actor_type, "user")),
        (filters.application, APPLICATIONS, AuditEvent.application),
        (filters.category, CATEGORIES, category_expression()),
        (filters.status, STATUSES, status_expression()),
    ):
        if value is not None:
            if value not in options:
                raise HTTPException(422, "Select an available filter.")
            rules.append(field == value)
    return rules


def event_data(row: AuditEvent, *, administrator: bool):
    category, status = classification(row.action)
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "user_id": row.actor_id,
        "timestamp": row.created_at,
        "actor": row.actor_type or "user",
        "category": row.category or category,
        "status": row.status or status,
        "action": row.action,
        "description": row.action.replace("_", " ").capitalize(),
        "application": row.application,
        "mode": row.mode,
        "resource_id": None if administrator else row.resource_id,
        "permission": row.permission,
        "approval_id": None if administrator else row.approval_id,
        "workflow_id": None if administrator else row.workflow_id,
        "correlation_id": None if administrator else row.correlation_id,
        "error": ERRORS.get(row.error_code),
    }


def metrics(db: Db, rules: Iterable):
    return (
        db.execute(
            select(
                func.count().label("total"),
                *(
                    func.count().filter(status_expression() == code).label(code)
                    for code in (
                        "completed",
                        "failed",
                        "denied",
                        "rejected",
                        "pending",
                        "attempted",
                        "approved",
                        "unknown",
                        "expired",
                        "superseded",
                    )
                ),
                func.count().filter(category_expression() == "automation").label("automation"),
            )
            .select_from(AuditEvent)
            .where(*rules)
        )
        .mappings()
        .one()
    )


def pending_count(db: Db, identity: Identity, now: datetime):
    if identity.member.role != "executive":
        return None
    return sum(
        db.scalar(
            select(func.count())
            .select_from(model)
            .where(
                model.workspace_id == identity.workspace.id,
                model.owner_id == identity.user.id,
                model.status == "pending",
                model.created_at > now - LIFETIME,
            )
        )
        for model in (ActionApproval, LiveApproval)
    )


def order():
    return AuditEvent.created_at.desc(), AuditEvent.id.desc()


@router.get("")
def timeline(db: Db, identity: CurrentIdentity, filters: AuditFilters):
    page = filters.page
    now = datetime.now(UTC)
    tz = ZoneInfo(identity.user.timezone)
    rules = criteria(identity, filters, now, tz)
    today = criteria(identity, Filters(), now, tz)
    # Daily totals stay tied to today's local date while the timeline is filtered.
    ai_scope = [*today, AuditEvent.actor_type.in_(("assistant", "automation"))]
    summary = metrics(db, ai_scope)
    category = category_expression().label("category")
    completed_by_category = db.execute(
        select(category, func.count())
        .where(*ai_scope, status_expression() == "completed")
        .group_by(category)
        .order_by(category)
    ).all()
    scoped_metrics = metrics(db, rules)
    rows = db.scalars(
        select(AuditEvent).where(*rules).order_by(*order()).offset((page - 1) * 40).limit(40)
    )
    return {
        "events": [
            event_data(row, administrator=identity.member.role == "administrator") for row in rows
        ],
        "page": page,
        "total": scoped_metrics["total"],
        "timezone": tz.key,
        "today": dict(metrics(db, today)),
        "pending_approvals": pending_count(db, identity, now),
        "daily_summary": dict(summary),
        "daily_completed_categories": dict(completed_by_category),
        "local_date": now.astimezone(tz).date(),
    }


@router.get("/export/{format}")
def export(
    format: Literal["csv", "print"], db: Db, identity: CurrentIdentity, filters: AuditFilters
):
    now = datetime.now(UTC)
    tz = ZoneInfo(identity.user.timezone)
    rules = criteria(identity, filters, now, tz)
    rows = list(
        db.scalars(select(AuditEvent).where(*rules).order_by(*order()).limit(REPORT_LIMIT + 1))
    )
    if len(rows) > REPORT_LIMIT:
        raise HTTPException(
            422, "Narrow the date range or filters to export at most 10,000 entries."
        )
    columns = (
        "timestamp",
        "description",
        "status",
        "actor",
        "category",
        "application",
        "mode",
        "action",
        "id",
        "workspace_id",
        "user_id",
        "resource_id",
        "permission",
        "approval_id",
        "workflow_id",
        "correlation_id",
        "error",
    )
    values = []
    for row in rows:
        item = event_data(row, administrator=identity.member.role == "administrator")
        item["timestamp"] = row.created_at.astimezone(tz).isoformat()
        values.append([str(item[key]) if item[key] is not None else "" for key in columns])
    if format == "csv":
        output = StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(columns)
        writer.writerows(
            [
                ("'" + value) if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value
                for value in row
            ]
            for row in values
        )
        return Response(
            output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="audit-activity.csv"'},
        )
    visible = 7
    heading = "".join(
        f"<th>{escape(key.replace('_', ' ').title())}</th>" for key in columns[:visible]
    )
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(value)}</td>" for value in row[:visible]) + "</tr>"
        for row in values
    )
    report = metrics(db, rules)
    start, end = bounds(filters, now, tz)
    first_day = start.astimezone(tz).date()
    last_day = end.astimezone(tz).date() - timedelta(days=1)
    totals = " · ".join(
        f"{key.replace('_', ' ').title()} {report[key]}"
        for key in ("total", "completed", "failed", "denied", "rejected", "automation")
    )
    return HTMLResponse(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Audit and Activity</title>'
        "<style>body{font:14px system-ui;margin:2rem}table{border-collapse:collapse;width:100%}"
        "td,th{padding:.35rem;text-align:left;border-bottom:1px solid #999}tr{break-inside:avoid}"
        "@media print{body{margin:0}}</style>"
        f"<h1>Audit &amp; Activity</h1><p>{escape(identity.workspace.name)} · {escape(tz.key)}</p>"
        f"<p>{first_day} to {last_day}</p><p>{escape(totals)}</p>"
        f"<table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table></html>",
        headers={
            "Content-Security-Policy": (
                "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
            )
        },
    )


@router.get("/{key}")
def detail(key: UUID, db: Db, identity: CurrentIdentity):
    row = db.scalar(select(AuditEvent).where(AuditEvent.id == key, *visibility(identity)))
    if row is None:
        raise HTTPException(404, "Audit activity is unavailable.")
    return event_data(row, administrator=identity.member.role == "administrator")
