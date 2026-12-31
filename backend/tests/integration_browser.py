"""Synthetic upstream for the isolated Playwright localhost verification."""

from base64 import urlsafe_b64encode
from urllib.parse import parse_qs

import httpx
from cryptography.fernet import Fernet

from app.main import create_app
from app.settings import Settings


def integration_app():
    settings = Settings(
        google_client_id="browser-google-fixture",
        google_client_secret="synthetic",
        microsoft_client_id="browser-microsoft-fixture",
        microsoft_client_secret="synthetic",
        integration_token_key=Fernet.generate_key().decode(),
    )
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")

    def upstream(request):
        path = request.url.path
        if request.url.host == "oauth2.googleapis.com" and path == "/token":
            code = parse_qs(request.content.decode())["code"][0]
            assert code in {
                "synthetic-browser-code",
                "synthetic-signup-chromium",
                "synthetic-signup-mobile",
            }
            return httpx.Response(
                200,
                json={
                    "access_token": code,
                    "refresh_token": "synthetic-refresh",
                    "expires_in": 3600,
                    "token_type": "Bearer",
                },
            )
        if request.url.host == "login.microsoftonline.com" and path.endswith("/token"):
            assert parse_qs(request.content.decode())["code"] == ["synthetic-outlook-code"]
            return httpx.Response(
                200,
                json={
                    "access_token": "demo-graph",
                    "token_type": "Bearer",
                    "refresh_token": "synthetic",
                    "expires_in": 3600,
                },
            )
        if request.url.host == "graph.microsoft.com":
            assert request.headers["authorization"] == "Bearer demo-graph"
            if path == "/v1.0/me":
                return httpx.Response(
                    200, json={"id": "demo-microsoft", "mail": "outlook-demo@example.test"}
                )
            message = {
                "id": "outlook/message",
                "conversationId": "outlook/conversation",
                "subject": "Synthetic Outlook agenda",
                "from": {"emailAddress": {"address": "fixture@example.test"}},
                "body": {
                    "contentType": "text",
                    "content": "Synthetic Outlook conversation contents",
                },
            }
            if path in {"/v1.0/me/messages", "/v1.0/me/mailFolders/inbox/messages"}:
                return httpx.Response(200, json={"value": [message]})
            if path == "/v1.0/me/messages/outlook/message":
                return httpx.Response(200, json=message)
            if path == "/v1.0/me/calendar/calendarView":
                return httpx.Response(200, json={"value": []})
            if path == "/v1.0/me/messages/outlook/message/reply":
                return httpx.Response(202)
            return httpx.Response(404)
        if path == "/v1/userinfo":
            token = request.headers["authorization"].removeprefix("Bearer ")
            if token.startswith("synthetic-signup-"):
                project = token.removeprefix("synthetic-signup-")
                return httpx.Response(
                    200,
                    json={
                        "sub": token,
                        "name": "Google Executive",
                        "email": f"google-{project}@example.test",
                        "email_verified": True,
                    },
                )
            return httpx.Response(
                200,
                json={"sub": "browser-demo", "email": "demo@example.test", "email_verified": True},
            )

        if path.endswith("/gmail/v1/users/me/messages"):
            return httpx.Response(
                200, json={"messages": [{"id": "demo-message", "threadId": "demo-thread"}]}
            )
        if path.endswith(("/messages/demo-message", "/threads/demo-thread")):
            message = {
                "id": "demo-message",
                "threadId": "demo-thread",
                "payload": {
                    "mimeType": "text/plain",
                    "headers": [
                        {"name": "From", "value": "Fixture <fixture@example.test>"},
                        {"name": "Subject", "value": "Synthetic procurement"},
                        {"name": "Message-ID", "value": "<synthetic@example.test>"},
                    ],
                    "body": {"data": urlsafe_b64encode(b"Demo thread contents").decode()},
                },
            }
            return httpx.Response(
                200, json={"messages": [message]} if "/threads/" in path else message
            )
        if path == "/drive/v3/files":
            return httpx.Response(
                200,
                json={
                    "files": [
                        {
                            "id": "demo-file",
                            "name": "Demo PDF",
                            "mimeType": "application/pdf",
                            "capabilities": {"canDownload": True},
                        },
                    ]
                },
            )
        if path == "/drive/v3/files/demo-file":
            if request.url.params.get("alt") == "media":
                return httpx.Response(200, content=b"%PDF-demo")
            return httpx.Response(
                200,
                json={
                    "name": "Demo PDF",
                    "mimeType": "application/pdf",
                    "capabilities": {"canDownload": True},
                },
            )
        if path.endswith("/messages/send"):
            return httpx.Response(200, json={"id": "browser-receipt"})
        return httpx.Response(404)

    return create_app(settings, provider_transport=httpx.MockTransport(upstream))
