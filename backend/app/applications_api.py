from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.application_catalog import APPLICATIONS, normalize_scopes
from app.application_state import application_lock, legacy_grant_enabled, preference_for_update
from app.capabilities import guard
from app.identity_api import CurrentIdentity, Db, audit, same_origin
from app.integration_models import ApplicationPreference, ProviderConnection
from app.integration_oauth import connection_query, decrypt, start, vault

router = APIRouter(prefix="/api/v1/applications")


class AppAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: UUID
    return_to_setup: bool = False
    shared: bool = False


def catalog_item(key, item, rows, preference, providers, cipher, now):
    dedicated = rows.get((item.provider, key))
    legacy = rows.get((item.provider, "bundle"))
    shared = (
        dedicated is None
        and legacy is not None
        and legacy_grant_enabled(legacy, preference)
        and bool(normalize_scopes(legacy.scopes) & normalize_scopes(item.permissions))
    )
    row = legacy if shared else dedicated
    configured = bool(item.provider and cipher and providers.configured(item.provider))
    mock = bool(row is None and preference and preference.mock)
    status = (
        "mock" if mock else "unavailable" if not configured else "live" if row else "disconnected"
    )
    error = preference.last_error if preference else None
    granted = row.scopes if row else list(item.permissions) if mock else []
    if shared:
        relevant = normalize_scopes(item.oauth_scopes())
        granted = [scope for scope in granted if normalize_scopes([scope]) <= relevant]
    requested = normalize_scopes(item.permissions)
    missing = requested - normalize_scopes(granted)
    credential = "none"
    if row:
        if not configured:
            credential = "unavailable"
            error = error or "Local OAuth configuration is unavailable."
        else:
            try:
                bundle = decrypt(cipher, row)
                if row.expires_at <= now:
                    credential = "refresh_available" if bundle.get("refresh") else "expired"
                    if credential == "expired":
                        status = "disconnected"
                        error = error or "Credentials expired. Reconnect this application."
                else:
                    credential = "valid"
            except HTTPException:
                credential = "unavailable"
                status = "unavailable"
                error = (
                    error or "Stored credentials could not be opened. Reconnect this application."
                )
            if missing and missing == requested:
                if status == "live":
                    status = "disconnected"
                error = error or "No application permissions are granted."
            elif missing:
                error = error or "Some requested permissions were declined."
    return {
        "key": key,
        "name": item.name,
        "description": item.description,
        "status": status,
        "connected_email": row.label if row else "demo@example.test" if mock else None,
        "permissions": granted,
        "requested_permissions": item.permissions,
        "last_synced_at": preference.last_synced_at
        if (preference and row and preference.synced_connection_id == row.id)
        else None,
        "expires_at": row.expires_at if row else None,
        "credential": credential,
        "last_error": error,
        "can_connect": configured,
        "can_mock": item.provider is not None and row is None,
        "can_disconnect": row is not None or mock,
        "shared": shared,
        "can_revoke": bool(row is not None and item.provider == "google" and configured),
    }


@router.get("")
def catalog(request: Request, db: Db, identity: CurrentIdentity):
    providers = request.app.state.providers
    try:
        cipher = vault(providers.settings)
    except HTTPException:
        cipher = None
    rows = {
        (row.provider, row.application): row
        for row in db.scalars(
            select(ProviderConnection).where(
                ProviderConnection.workspace_id == identity.workspace.id,
                ProviderConnection.owner_id == identity.user.id,
            )
        )
    }
    preferences = {
        row.application: row
        for row in db.scalars(
            select(ApplicationPreference).where(
                ApplicationPreference.workspace_id == identity.workspace.id,
                ApplicationPreference.owner_id == identity.user.id,
            )
        )
    }
    now = datetime.now(UTC)
    return {
        "workspace_id": identity.workspace.id,
        "applications": [
            catalog_item(key, item, rows, preferences.get(key), providers, cipher, now)
            for key, item in APPLICATIONS.items()
        ],
    }


def revoke_google(db, request, identity, row):
    providers = request.app.state.providers
    bundle = decrypt(vault(providers.settings), row)
    mode = "mock" if providers.transport is not None else "live"
    try:
        providers.revoke_google(bundle.get("refresh") or bundle["access"])
    except HTTPException:
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            "google_access_revocation_failed",
            category="applications",
            status="failed",
            application="google",
            mode=mode,
            error_code="provider_failed",
        )
        db.commit()
        raise
    connections = list(
        db.scalars(
            select(ProviderConnection)
            .where(
                ProviderConnection.workspace_id == identity.workspace.id,
                ProviderConnection.owner_id == identity.user.id,
                ProviderConnection.provider == "google",
                ProviderConnection.subject == row.subject,
            )
            .with_for_update()
        )
    )
    now = datetime.now(UTC)
    affected = {item.application for item in connections}
    if "bundle" in affected:
        affected.update(
            key
            for key, item in APPLICATIONS.items()
            if item.provider == "google"
            and db.scalar(connection_query(identity, "google", key)) is None
        )
    for item in connections:
        db.delete(item)
    for key in affected - {"bundle"}:
        preference = preference_for_update(db, identity, key)
        preference.last_error = None
        preference.last_synced_at = None
        preference.synced_connection_id = None
        preference.disconnected_at = now
    audit(
        db,
        identity.workspace.id,
        identity.user.id,
        "google_access_revoked",
        category="applications",
        status="completed",
        application="google",
        mode=mode,
    )
    db.commit()


@router.post("/{key}/{action}", dependencies=[Depends(same_origin)])
def change_application(
    key: str,
    action: Literal["connect", "mock", "disconnect", "revoke"],
    data: AppAction,
    request: Request,
    response: Response,
    db: Db,
    identity: CurrentIdentity,
):
    item = APPLICATIONS.get(key)
    if item is None or item.provider is None:
        raise HTTPException(404, "This application is not available to configure.")
    if data.workspace_id != identity.workspace.id:
        raise HTTPException(409, "The active workspace changed. Reload this page.")
    if action == "connect":
        result = start(
            db,
            request,
            response,
            item.provider,
            "application",
            application=key,
            return_to_setup=data.return_to_setup and identity.user.setup_pending,
        )
        return {**result, "provider": item.provider}

    guard(db, identity.workspace.id)
    application_lock(db, identity, key)
    row = db.scalar(connection_query(identity, item.provider, key).with_for_update())
    legacy = None if row else db.scalar(connection_query(identity, item.provider).with_for_update())
    preference = preference_for_update(db, identity, key)
    if legacy and (
        not legacy_grant_enabled(legacy, preference)
        or not normalize_scopes(legacy.scopes) & normalize_scopes(item.permissions)
    ):
        legacy = None
    if action == "revoke":
        if item.provider != "google" or not (row or legacy) or bool(legacy) != data.shared:
            raise HTTPException(409, "Refresh this page and select an active Google connection.")
        revoke_google(db, request, identity, row or legacy)
        return {"saved": True}
    if action == "mock":
        if row or legacy:
            raise HTTPException(409, "Disconnect the live grant before enabling mock mode.")
        if not preference.mock:
            preference.mock = True
            preference.last_error = None
            audit(
                db,
                identity.workspace.id,
                identity.user.id,
                f"{key}_mock_enabled",
                application=key,
                mode="mock",
            )
    else:
        if bool(legacy) != data.shared:
            raise HTTPException(409, "The grant changed. Review its current connection.")
        if row or legacy:
            db.delete(row or legacy)
            audit(
                db,
                identity.workspace.id,
                identity.user.id,
                "provider_disconnected" if legacy else f"{key}_disconnected",
                application=key,
            )
        elif preference.mock:
            audit(
                db,
                identity.workspace.id,
                identity.user.id,
                f"{key}_mock_disabled",
                application=key,
                mode="mock",
            )
        preference.mock = False
        preference.last_error = None
        preference.last_synced_at = None
        preference.synced_connection_id = None
        preference.disconnected_at = datetime.now(UTC)
    db.commit()
    return {"saved": True}
