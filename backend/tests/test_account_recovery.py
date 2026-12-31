import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import account_recovery
from app.identity_api import COOKIE_NAME, digest
from app.models import AccountLink, AuditEvent, User
from app.settings import Settings
from tests.test_accounts import (
    API,
    NEXT_PASSWORD,
    PASSWORD,
    client_for,
    login,
    register,
    signup_form,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1",
    reason="Run through the isolated PostgreSQL verifier.",
)
RESET = f"{API}/auth/password-reset"
VERIFY = f"{API}/me/email-verification"


@pytest.fixture
def mail(monkeypatch):
    settings = Settings(account_mail_port=11025)
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url), hide_parameters=True)
    messages = []
    monkeypatch.setattr(
        account_recovery,
        "send_link",
        lambda config, email, purpose, token: messages.append((email, purpose, token)),
    )
    try:
        yield settings, engine, messages
    finally:
        engine.dispose()


def request_token(client, messages, path, payload, purpose):
    before = len(messages)
    assert client.post(f"{path}/request", json=payload).status_code == 202
    assert len(messages) == before + 1
    _, actual_purpose, token = messages[-1]
    assert actual_purpose == purpose
    return token


def password_form(token):
    return {"token": token, "password": NEXT_PASSWORD, "password_confirmation": NEXT_PASSWORD}


def test_verified_reset_rotates_all_sessions_and_rejects_reuse(mail):
    settings, engine, messages = mail
    with client_for(settings) as owner, client_for(settings) as outsider:
        fixture = signup_form()
        email = fixture["email"].lower()
        register(owner, fixture)
        register(outsider, signup_form())
        outsider_session = outsider.cookies[COOKIE_NAME]
        payload = {"email": email}
        assert owner.post(f"{RESET}/request", json=payload).status_code == 202
        assert messages == []
        token = request_token(owner, messages, VERIFY, {}, "verify")
        assert outsider.post(f"{VERIFY}/confirm", json={"token": token}).status_code == 400
        assert owner.post(f"{VERIFY}/confirm", json={"token": token}).status_code == 204
        assert owner.post(f"{VERIFY}/confirm", json={"token": token}).status_code == 400
        assert owner.get(f"{API}/dashboard").json()["user"]["local_email_verified"]
        verified_session = owner.cookies[COOKIE_NAME]

        reset = request_token(outsider, messages, RESET, payload, "reset")
        assert outsider.post(f"{RESET}/request", json=payload).status_code == 202
        assert len(messages) == 2 and all(recipient == email for recipient, _, _ in messages)
        assert (
            outsider.post(f"{RESET}/confirm", json=password_form(token_urlsafe(32))).status_code
            == 400
        )
        assert outsider.post(f"{RESET}/confirm", json=password_form(token)).status_code == 400
        assert (
            outsider.post(
                f"{RESET}/confirm",
                json=password_form(reset),
                headers={"Origin": "http://localhost:9123"},
            ).status_code
            == 403
        )
        assert (
            outsider.post(
                f"{RESET}/confirm",
                json={**password_form(reset), "password_confirmation": PASSWORD},
            ).status_code
            == 422
        )
        outcome = outsider.post(f"{RESET}/confirm", json=password_form(reset))
        assert outcome.status_code == 204 and "set-cookie" not in outcome.headers
        assert outsider.cookies[COOKIE_NAME] == outsider_session
        assert owner.cookies[COOKIE_NAME] == verified_session
        assert owner.get(f"{API}/dashboard").status_code == 401
        assert outsider.post(f"{RESET}/confirm", json=password_form(reset)).status_code == 400
        assert login(owner, email, PASSWORD).status_code == 401
        assert login(owner, email, NEXT_PASSWORD).status_code == 204

        with Session(engine) as db:
            user = db.scalar(select(User).where(User.email == email))
            link = db.get(AccountLink, (user.id, "reset"))
            assert link.token_hash == digest(reset) and link.used_at
            actions = set(
                db.scalars(select(AuditEvent.action).where(AuditEvent.actor_id == user.id))
            )
            assert {
                "email_verify_requested",
                "local_email_verified",
                "email_reset_requested",
                "password_reset",
            } <= actions


def test_unknown_unverified_and_external_addresses_have_identical_request_responses(mail):
    settings, _, messages = mail
    with client_for(settings) as client:
        outside = {
            **signup_form(),
            "email": signup_form()["email"].replace("Example.test", "example.com"),
        }
        register(client, outside)
        assert client.post(f"{VERIFY}/request", json={}).status_code == 403
        unverified = signup_form()
        register(client, unverified)
        results = [
            client.post(f"{RESET}/request", json={"email": email})
            for email in (outside["email"], unverified["email"], signup_form()["email"])
        ]
        assert {(result.status_code, result.content) for result in results} == {(202, b"null")}
        assert messages == []


def test_expired_replaced_and_concurrent_reset_links(mail):
    settings, engine, messages = mail
    with client_for(settings) as client:
        fixture = signup_form()
        email = fixture["email"].lower()
        register(client, fixture)
        verify = request_token(client, messages, VERIFY, {}, "verify")
        assert client.post(f"{VERIFY}/confirm", json={"token": verify}).status_code == 204
        reset = request_token(client, messages, RESET, {"email": email}, "reset")
        with Session(engine) as db:
            user = db.scalar(select(User).where(User.email == email))
            link = db.get(AccountLink, (user.id, "reset"))
            link.issued_at -= timedelta(minutes=16)
            link.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            db.commit()
        assert client.post(f"{RESET}/confirm", json=password_form(reset)).status_code == 400
        replacement = request_token(client, messages, RESET, {"email": email}, "reset")
        assert replacement != reset
        assert client.post(f"{RESET}/confirm", json=password_form(reset)).status_code == 400

    def confirm():
        with client_for(settings) as browser:
            return browser.post(f"{RESET}/confirm", json=password_form(replacement)).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: confirm(), range(2))) == [204, 400]
