import json
from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import compare_digest, token_urlsafe

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, Response
from pydantic import Field
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.accounts import create_personal_account, initial_membership
from app.application_catalog import APPLICATIONS, normalize_scopes
from app.application_state import application_lock, preference_for_update
from app.capabilities import guard
from app.identity_api import COOKIE_NAME, audit, digest, issue_session, resolve_identity
from app.identity_schemas import normalize_email
from app.integration_models import GoogleIdentity, OAuthAttempt, ProviderConnection
from app.integration_providers import ProviderError
from app.integration_schemas import Provider, Strict
from app.models import User

FLOW_COOKIE = "executive_oauth"
FLOW_AGE = 600
ACCOUNT_ENTRY = {"signin", "signup"}


class Callback(Strict):
    state: str = Field(default="", max_length=150)
    code: str = Field(default="", max_length=4096)
    error: str = Field(default="", max_length=120)


def vault(settings):
    try:
        if settings.integration_token_key:
            return Fernet(settings.integration_token_key.get_secret_value().encode())
    except (ValueError, TypeError):
        pass
    raise HTTPException(503, "Configure a valid integration token key first.")


def connection_query(identity, provider, application="bundle"):
    return select(ProviderConnection).where(
        ProviderConnection.workspace_id == identity.workspace.id,
        ProviderConnection.owner_id == identity.user.id,
        ProviderConnection.provider == provider,
        ProviderConnection.application == application,
    )


def start(db, request, response, provider, purpose, *, application=None, return_to_setup=False):
    providers = request.app.state.providers
    if not providers.configured(provider):
        raise HTTPException(503, "This provider is not configured.")
    if purpose not in {"connect", "application"} and provider != "google":
        raise HTTPException(422, "Local sign-in linking is available with Google.")
    if purpose == "signup" and request.app.state.settings.auth_mode != "local":
        raise HTTPException(403, "Application registration is disabled.")
    if purpose in {"connect", "application"}:
        vault(providers.settings)
    identity = None if purpose in ACCOUNT_ENTRY else resolve_identity(request, db, lock=False)
    now = datetime.now(UTC)
    state, browser, verifier = token_urlsafe(32), token_urlsafe(32), token_urlsafe(48)
    db.execute(delete(OAuthAttempt).where(OAuthAttempt.expires_at <= now))
    previous = request.cookies.get(FLOW_COOKIE, "")
    if previous:
        db.execute(delete(OAuthAttempt).where(OAuthAttempt.browser_hash == digest(previous)))
    db.add(
        OAuthAttempt(
            state_hash=digest(state),
            browser_hash=digest(browser),
            verifier=verifier,
            provider=provider,
            purpose=purpose,
            application=application,
            return_to_setup=return_to_setup,
            session_hash=identity.login.token_hash if identity else None,
            workspace_id=identity.workspace.id if identity else None,
            expires_at=now + timedelta(seconds=FLOW_AGE),
        )
    )
    db.commit()
    response.set_cookie(FLOW_COOKIE, browser, max_age=FLOW_AGE, httponly=True, samesite="lax")
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
    scopes = APPLICATIONS[application].oauth_scopes() if application else None
    return {"url": providers.authorize(provider, purpose, state, challenge, scopes=scopes)}


def token_bundle(tokens, previous=None):
    refresh = tokens.get("refresh_token")
    if not isinstance(refresh, str) or not refresh:
        refresh = (previous or {}).get("refresh")
    return {"access": tokens["access_token"], "refresh": refresh}


def token_scopes(tokens, defaults):
    granted = tokens.get("scope")
    return sorted(set(granted.split() if isinstance(granted, str) and granted else defaults))


def save_callback(
    db: Session, request: Request, response: Response, provider: Provider, data: Callback
) -> str:
    now = datetime.now(UTC)
    attempt = db.get(OAuthAttempt, digest(data.state), with_for_update=True)
    browser = request.cookies.get(FLOW_COOKIE, "")
    if (
        not attempt
        or attempt.provider != provider
        or attempt.expires_at <= now
        or len(browser) != 43
        or not compare_digest(attempt.browser_hash, digest(browser))
    ):
        raise HTTPException(400, "The authorization request expired or did not match.")
    purpose, verifier, session_hash, workspace_id = (
        attempt.purpose,
        attempt.verifier,
        attempt.session_hash,
        attempt.workspace_id,
    )
    application, return_to_setup = attempt.application, attempt.return_to_setup
    started_at = attempt.expires_at - timedelta(seconds=FLOW_AGE)
    db.delete(attempt)
    db.commit()

    identity = None
    if purpose not in ACCOUNT_ENTRY:
        cookie = request.cookies.get(COOKIE_NAME, "")
        if not session_hash or not compare_digest(session_hash, digest(cookie)):
            raise HTTPException(401, "The original session is required.")
        identity = resolve_identity(request, db, lock=True)
        if identity.workspace.id != workspace_id:
            raise HTTPException(403, "The workspace changed during authorization.")
    if application is not None:
        destination = "/setup" if return_to_setup else "/connected-applications"
        return save_application(
            db, request, identity, application, data, verifier, started_at, destination
        )
    if data.error or not data.code:
        raise HTTPException(400, "Authorization was cancelled or declined.")
    providers = request.app.state.providers
    tokens = providers.exchange(provider, code=data.code, verifier=verifier)
    if purpose in ACCOUNT_ENTRY:
        return google_account_entry(db, request, response, purpose, tokens["access_token"], now)
    subject, label = providers.profile(provider, tokens["access_token"])
    if purpose == "link":
        if label.casefold() != identity.user.email.casefold():
            raise HTTPException(403, "Link a Google account matching your provisioned email.")
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": "google-signin:" + subject},
        )
        linked = db.get(GoogleIdentity, subject)
        user_link = db.scalar(
            select(GoogleIdentity).where(GoogleIdentity.user_id == identity.user.id)
        )
        if (linked and linked.user_id != identity.user.id) or (
            user_link and user_link.subject != subject
        ):
            raise HTTPException(409, "This Google link already belongs to a different account.")
        if not linked:
            db.add(GoogleIdentity(subject=subject, user_id=identity.user.id))
        audit(db, identity.workspace.id, identity.user.id, "google_signin_linked")
    else:
        guard(db, identity.workspace.id)
        cipher = vault(providers.settings)
        old = db.scalar(connection_query(identity, provider).with_for_update())
        if old and old.subject != subject:
            raise HTTPException(409, "Disconnect the previous provider account first.")
        bundle = token_bundle(tokens, decrypt(cipher, old) if old else None)
        if not old:
            old = ProviderConnection(
                workspace_id=identity.workspace.id,
                owner_id=identity.user.id,
                provider=provider,
                subject=subject,
            )
            db.add(old)
        old.label = label
        old.encrypted_token = cipher.encrypt(json.dumps(bundle).encode()).decode()
        scopes = token_scopes(tokens, providers.scopes(provider, "connect"))
        if old.scopes is not None and normalize_scopes(scopes) != normalize_scopes(old.scopes):
            audit(
                db,
                identity.workspace.id,
                identity.user.id,
                "provider_permissions_changed",
                application=provider,
            )
        old.scopes = scopes
        old.expires_at = now + timedelta(seconds=tokens["expires_in"])
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            "provider_connected",
            application=provider,
            mode="mock" if providers.transport is not None else "live",
        )
    db.commit()
    return "/integrations?oauth=connected"


def save_application(db, request, identity, key, data, verifier, started_at, destination):
    definition = APPLICATIONS[key]
    provider = definition.provider
    providers = request.app.state.providers
    guard(db, identity.workspace.id)
    application_lock(db, identity, key)
    old = db.scalar(connection_query(identity, provider, key).with_for_update())
    preference = preference_for_update(db, identity, key)
    if preference.disconnected_at is not None and preference.disconnected_at >= started_at:
        return destination + "?oauth=failed"

    try:
        if data.error or not data.code:
            raise HTTPException(400, "Provider authorization was cancelled or declined.")
        cipher = vault(providers.settings)
        tokens = providers.exchange(provider, code=data.code, verifier=verifier)
        scopes = token_scopes(tokens, definition.oauth_scopes())
        if not normalize_scopes(scopes) & normalize_scopes(definition.permissions):
            raise HTTPException(403, "The provider granted no application permissions.")
        subject, label = providers.profile(provider, tokens["access_token"])
        if old and old.subject != subject:
            raise HTTPException(409, "Disconnect this application before choosing another account.")
        previous = None
        if old and not tokens.get("refresh_token"):
            try:
                previous = decrypt(cipher, old)
            except HTTPException:
                # Fresh consent can replace credentials encrypted under a retired key.
                pass
        bundle = token_bundle(tokens, previous)
    except HTTPException as exc:
        preference.last_error = str(exc.detail)[:160]
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            f"{key}_authorization_failed",
            application=key,
            mode="mock" if providers.transport is not None else "live",
            error_code="provider_failed",
        )
        db.commit()
        return destination + "?oauth=failed"

    if old is None:
        old = ProviderConnection(
            workspace_id=identity.workspace.id,
            owner_id=identity.user.id,
            provider=provider,
            application=key,
            subject=subject,
        )
        db.add(old)
        preference.last_synced_at = None
    elif normalize_scopes(old.scopes) != normalize_scopes(scopes):
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            f"{key}_permissions_changed",
            application=key,
            mode="mock" if providers.transport is not None else "live",
        )
    old.label = label
    old.scopes = scopes
    old.encrypted_token = cipher.encrypt(json.dumps(bundle).encode()).decode()
    old.expires_at = datetime.now(UTC) + timedelta(seconds=tokens["expires_in"])
    preference.mock = False
    preference.last_error = None
    audit(
        db,
        identity.workspace.id,
        identity.user.id,
        f"{key}_connected",
        application=key,
        mode="mock" if providers.transport is not None else "live",
    )
    db.commit()
    return destination + "?oauth=connected"


def google_account_entry(db, request, response, purpose, access, now):
    providers = request.app.state.providers
    if purpose == "signup" and request.app.state.settings.auth_mode != "local":
        raise HTTPException(403, "Application registration is disabled.")
    subject, label, name = providers.profile("google", access, include_name=True)
    if purpose == "signup":
        # Serialize sign-up for this subject with explicit linking from Integrations.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": "google-signin:" + subject},
        )
    linked = db.get(GoogleIdentity, subject)
    if linked is None:
        if purpose != "signup":
            raise HTTPException(403, "Create or link your application account first.")
        name = "".join(character for character in name if character.isprintable()).strip()
        member = create_personal_account(
            db, email=normalize_email(label), full_name=name[:160] or "Executive", password=None
        )
        db.add(GoogleIdentity(subject=subject, user_id=member.user_id))
        audit(db, member.workspace_id, member.user_id, "account_registered_google")
        issue_session(db, request, response, member, now, 0, action="signed_in_google")
        return "/setup"

    user = db.get(User, linked.user_id, with_for_update=True)
    member = initial_membership(db, linked.user_id) if user else None
    if member is None:
        raise HTTPException(403, "No local workspace membership is assigned.")
    destination = "/setup" if user.setup_pending else "/"
    issue_session(
        db, request, response, member, now, user.credential_version, action="signed_in_google"
    )
    return destination


def decrypt(cipher, row):
    try:
        return json.loads(cipher.decrypt(row.encrypted_token.encode()))
    except (InvalidToken, ValueError):
        raise HTTPException(503, "The stored provider credentials could not be opened.") from None


def access_token(
    providers, row, required, db, identity, *, force_refresh=False, commit_failures=True
):
    cipher = vault(providers.settings)
    bundle = decrypt(cipher, row)
    if force_refresh or row.expires_at <= datetime.now(UTC) + timedelta(seconds=45):
        if not bundle["refresh"]:
            raise HTTPException(409, "Reconnect the provider to renew access.")
        try:
            tokens = providers.exchange(row.provider, refresh=bundle["refresh"])
        except ProviderError as exc:
            if exc.provider_status in {400, 401}:
                row.expires_at = datetime.now(UTC)
                row.encrypted_token = cipher.encrypt(
                    json.dumps({**bundle, "refresh": None}).encode()
                ).decode()
                audit(
                    db,
                    identity.workspace.id,
                    identity.user.id,
                    "provider_refresh_failed",
                    application=row.provider if row.application == "bundle" else row.application,
                    category="applications",
                    error_code="provider_failed",
                )
                if commit_failures:
                    db.commit()
                raise HTTPException(
                    409, "Provider authorization expired or was revoked. Reconnect to continue."
                ) from exc
            raise
        bundle = token_bundle(tokens, bundle)
        scopes = token_scopes(tokens, row.scopes)
        if normalize_scopes(scopes) != normalize_scopes(row.scopes):
            action = (
                "provider_permissions_changed"
                if row.application == "bundle"
                else f"{row.application}_permissions_changed"
            )
            audit(db, identity.workspace.id, identity.user.id, action)
        row.scopes = scopes
        row.encrypted_token = cipher.encrypt(json.dumps(bundle).encode()).decode()
        row.expires_at = datetime.now(UTC) + timedelta(seconds=tokens["expires_in"])
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            "provider_token_refreshed",
            application=row.provider if row.application == "bundle" else row.application,
            mode="mock" if providers.transport is not None else "live",
        )
    scopes = normalize_scopes(row.scopes)
    needed = normalize_scopes((required,) if isinstance(required, str) else required)
    if not needed <= scopes:
        if commit_failures:
            db.commit()
        raise HTTPException(403, "Reconnect and approve the required provider permission.")
    return bundle["access"]
