import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.llm_usage import InferenceScope, reserve
from app.main import create_app
from app.meeting_models import Meeting, MeetingSource
from app.models import Workspace
from app.openai_provider import ModelError, OllamaProvider
from app.settings import Settings
from tests.test_accounts import API, register, signup_form
from tests.test_capabilities import choose, decide

ASSISTANT = API + "/assistant"


def step(action, **values):
    return {"action": action, **values}


def test_ollama_uses_loopback_and_maps_rate_and_timeout():
    def handler(request):
        assert request.url.host == "127.0.0.1" and request.url.path == "/api/chat"
        body = json.loads(request.content)
        assert (
            body["think"] is False
            and body["stream"] is False
            and "authorization" not in request.headers
        )
        if "limited" in request.content.decode():
            return httpx.Response(429, headers={"Retry-After": "7"})
        if "timeout" in request.content.decode():
            raise httpx.ReadTimeout("test")
        return httpx.Response(
            200,
            json={
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 12,
                "eval_count": 8,
                "message": {
                    "content": json.dumps(
                        {"steps": [step("workspace_summary"), step("executive_briefing")]}
                    )
                },
            },
        )

    model = OllamaProvider(Settings(), httpx.MockTransport(handler))
    assert [item.action for item in model.decide("Check everything", []).steps] == [
        "workspace_summary",
        "executive_briefing",
    ]
    with pytest.raises(ModelError) as limited:
        model.decide("limited", [])
    assert limited.value.status_code == 429 and limited.value.headers["Retry-After"] == "7"
    with pytest.raises(ModelError) as timed:
        model.decide("timeout", [])
    assert timed.value.status_code == 504
    with pytest.raises(ValueError):
        Settings(llm_ollama_url="https://outside.example.test")


@pytest.mark.skipif(os.environ.get("RUN_IDENTITY_TESTS") != "1", reason="Use disposable PostgreSQL")
def test_model_plan_cannot_send_or_grant_and_usage_is_durable():
    settings = Settings(
        assistant_provider="openai",
        openai_api_key="fixture-openai",
        llm_daily_calls=3,
        llm_calls_per_minute=3,
    )
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    seen = []

    def provider(request):
        payload = json.loads(request.content)
        seen.append(payload)
        if "tools" in payload:
            plan = {
                "steps": [
                    step("workspace_summary"),
                    step("draft_email", text="fixture@example.test", instruction="Thank them."),
                ]
            }
            output = [
                {"type": "function_call", "name": "assistant_plan", "arguments": json.dumps(plan)}
            ]
        else:
            assert json.loads(payload["input"]) == {"instruction": "Thank them."}
            output = [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": json.dumps({"text": "Thank you for your help."}),
                        }
                    ],
                }
            ]
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "output": output,
                "usage": {"input_tokens": 35, "output_tokens": 15},
            },
        )

    with (
        TestClient(create_app(settings, llm_transport=httpx.MockTransport(provider))) as user,
        TestClient(create_app(settings)) as other,
    ):
        for client in (user, other):
            client.headers["Origin"] = settings.frontend_origin
            register(client, signup_form())
        conversation = user.post(ASSISTANT + "/conversations").json()["id"]
        path = f"{ASSISTANT}/conversations/{conversation}/messages"

        def send(request_id):
            return user.post(
                path,
                json={
                    "request_id": request_id,
                    "content": "Show workspace and draft to fixture@example.test",
                },
            )

        denied = send(str(uuid4()))
        assert denied.status_code == 200, denied.text
        assert denied.json()["approvals"] == [] and len(seen) == 1
        assert "Permission required" in denied.json()["messages"][-1]["content"]
        choose(user, "mail_send")
        key = str(uuid4())
        approved_for_review = send(key)
        assert approved_for_review.status_code == 200, approved_for_review.text
        receipt = approved_for_review.json()
        assert "Membership count" in receipt["messages"][-1]["content"]
        assert len(receipt["approvals"]) == 1 and receipt["approvals"][0]["status"] == "pending"
        assert receipt["approvals"][0]["proposal"]["body"] == "Thank you for your help."
        assert not any(
            row["action"] == "email_sent" for row in user.get(API + "/audit").json()["events"]
        )
        assert send(key).status_code == 200 and len(seen) == 3
        assert send(str(uuid4())).status_code == 429 and len(seen) == 3
        assert decide(user, receipt["approvals"][0]["id"], "reject").status_code == 200

        own = user.get(ASSISTANT + "/usage").json()["providers"]
        assert own == [
            {
                "provider": "openai",
                "requests": 3,
                "unconfirmed_requests": 0,
                "input_tokens": 105,
                "output_tokens": 45,
            }
        ]
        assert other.get(ASSISTANT + "/usage").json()["providers"] == []
        audit = user.get(API + "/audit", params={"application": "openai"}).json()["events"]
        assert sum(row["status"] == "completed" for row in audit) == 3
        assert any(row["action"] == "model_budget_denied" for row in audit)
        assert all(row["mode"] == "mock" for row in audit)
        assert "Thank you" not in json.dumps(audit)


@pytest.mark.skipif(os.environ.get("RUN_IDENTITY_TESTS") != "1", reason="Use disposable PostgreSQL")
def test_local_meeting_summary_is_revocable_and_reservations_are_atomic():
    settings = Settings(assistant_provider="ollama")
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")

    def provider(request):
        payload = json.loads(request.content)
        data = json.loads(payload["messages"][-1]["content"])
        if "latest_command" in data:
            result = {"steps": [step("summarize_meeting", text="Private fixture")]}
        else:
            assert data == {"excerpts": ["The project was approved for a synthetic test."]}
            result = {"text": "The project was approved for a synthetic test."}
        return httpx.Response(
            200,
            json={
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 20,
                "eval_count": 15,
                "message": {
                    "content": json.dumps(result),
                    "thinking": "Internal reasoning fixture",
                },
            },
        )

    app = create_app(settings, llm_transport=httpx.MockTransport(provider))
    with TestClient(app) as browser:
        browser.headers["Origin"] = settings.frontend_origin
        dashboard, _ = register(browser, signup_form())
        workspace = UUID(dashboard["active_workspace"]["id"])
        choose(browser, "meetings")
        with Session(app.state.engine) as db:
            actor = db.get(Workspace, workspace).owner_id
            meeting = Meeting(
                id=uuid4(),
                workspace_id=workspace,
                owner_id=actor,
                title="Private fixture",
                held_at=datetime.now(UTC),
                attendees=[],
                visibility="private",
                revision=1,
            )
            db.add(meeting)
            db.flush()
            db.add(
                MeetingSource(
                    meeting_id=meeting.id,
                    uploaded_by=actor,
                    kind="transcript",
                    content_type="text/plain",
                    digest="e" * 64,
                    byte_count=51,
                    state="ready",
                    attempts=1,
                    lines=[{"text": "The project was approved for a synthetic test."}],
                    summary={"overview": [1]},
                )
            )
            db.commit()
        thread = (
            ASSISTANT + "/conversations/" + browser.post(ASSISTANT + "/conversations").json()["id"]
        )
        response = browser.post(
            thread + "/messages",
            json={
                "request_id": str(uuid4()),
                "content": "Summarize Private fixture.",
            },
        )
        assert response.status_code == 200, response.text
        assert "approved for a synthetic test" in response.json()["messages"][-1]["content"]
        choose(browser, "meetings", "revoke")
        card = browser.get(thread).json()["messages"][-1]
        assert card["content"] == "The sources for this answer are no longer available."
        assert "Internal reasoning fixture" not in browser.get(API + "/audit").text

        context = InferenceScope(app.state.engine, workspace, actor, None)
        limit = settings.model_copy(update={"llm_daily_calls": 3, "llm_calls_per_minute": 3})
        with ThreadPoolExecutor(max_workers=3) as pool:
            reservations = list(
                pool.map(
                    lambda _: reserve(context, limit, "ollama", 40, "mock", "assistant_plan"),
                    range(3),
                )
            )
        assert sum(value is not None for value in reservations) == 1
