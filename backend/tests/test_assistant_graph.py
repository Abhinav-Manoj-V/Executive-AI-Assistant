from langsmith import tracing_context

from app.assistant_graph import (
    ConversationTurn,
    MockProvider,
    WorkspaceContext,
    build_graph,
    run_mock_turn,
)


def test_demo_language_and_common_voice_transcriptions_match_bounded_tools():
    model = MockProvider()
    assert (
        model.decide("Give me my executive briefing for today.", [])["action"]
        == "executive_briefing"
    )
    assert (
        model.decide("Prepare me for my upcoming project review meeting.", [])["action"]
        == "prepare_meeting"
    )
    assert (
        model.decide(
            "Find the latest email about our project review and draft a professional reply.", []
        )["topic"]
        == "our project review"
    )
    assert model.decide("Show in box.", [])["area"] == "inbox"
    assert (
        model.decide("Send an email to demo@example.test confirming attendance.", [])["action"]
        == "draft_email"
    )
    plan = model.decide("Schedule a project review meeting tomorrow at ten A M.", [])
    assert (plan["action"], plan["day"], plan["hour"]) == ("schedule_event", "tomorrow", 10)


def test_graph_reads_workspace_and_uses_context_for_clarification():
    context = WorkspaceContext("Operations", "administrator", 2, "private")
    summary = run_mock_turn("Show workspace summary", [], context)
    assert summary.kind == "answer"
    assert "Operations" in summary.text and "Membership count: 2" in summary.text
    assert summary.approval is None

    question = run_mock_turn("Set meeting privacy", [], context)
    assert question.kind == "clarification"
    follow_up = run_mock_turn(
        "workspace", [ConversationTurn(question.kind, question.text)], context
    )
    assert follow_up.kind == "proposal"
    assert follow_up.approval.arguments.meeting_visibility == "workspace"
    assert run_mock_turn("workspace", [], context).approval is None


def test_registry_rejects_unknown_tools_and_invalid_typed_arguments():
    context = WorkspaceContext("Operations", "administrator", 1, "private")

    class Provider:
        def __init__(self, output):
            self.output = output

        def decide(self, prompt, history):
            return self.output

    for invalid in (
        {"action": "send_email", "arguments": {"to": "outside@example.test"}},
        {"action": "set_meeting_visibility", "arguments": {"meeting_visibility": "public"}},
        {"action": "workspace_summary", "arguments": {"workspace_id": "a-different-workspace"}},
    ):
        with tracing_context(enabled=False):
            graph = build_graph(Provider(invalid))
            result = graph.invoke({"prompt": "test", "history": [], "workspace": context})["result"]
        assert result.kind == "answer" and "could not be validated" in result.text
        assert result.approval is None


def test_graph_writes_can_only_be_proposed_by_administrators():
    result = run_mock_turn(
        "Set meeting privacy to private",
        [],
        WorkspaceContext("Operations", "executive", 1, "workspace"),
    )
    assert result.kind == "answer" and "administrator" in result.text
    assert result.approval is None
