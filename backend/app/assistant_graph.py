import re
from dataclasses import dataclass, field
from typing import Annotated, Literal, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import Field, TypeAdapter, ValidationError, model_validator

from app.assistant_schemas import (
    EmptyToolInput,
    MeetingVisibilityInput,
    MessageKind,
    StrictModel,
)
from app.identity_schemas import Role, Visibility
from app.knowledge_schemas import Question
from app.productivity_tools import PRODUCTIVITY_INTENTS, ProductivityIntent, command_intent

HELP = (
    'Try "Show workspace summary" or "Set meeting privacy to private". '
    'You can also say "Show inbox", "Show calendar", "Show tasks", or "Show reminders".'
)
PRIVACY_COMMAND = re.compile(
    r"(?:set|change) (?:the )?(?:default )?meeting (?:privacy|visibility)"
    r"(?: to(?:(?: )(?P<value>.*))?)?"
)


class WorkspaceSummaryCall(StrictModel):
    action: Literal["workspace_summary"]
    arguments: EmptyToolInput


class MeetingVisibilityCall(StrictModel):
    action: Literal["set_meeting_visibility"]
    arguments: MeetingVisibilityInput


class BriefingCall(StrictModel):
    action: Literal["executive_briefing"]
    arguments: EmptyToolInput


class PreparationCall(StrictModel):
    action: Literal["prepare_meeting"]
    arguments: EmptyToolInput


class KnowledgeCall(StrictModel):
    action: Literal["search_knowledge"]
    arguments: Question


class MeetingQuery(StrictModel):
    title: str | None = Field(default=None, max_length=160)


class MeetingSummaryCall(StrictModel):
    action: Literal["summarize_meeting"]
    arguments: MeetingQuery


class Reply(StrictModel):
    action: Literal["reply"]
    text: str = Field(min_length=1, max_length=2000)


class Clarify(StrictModel):
    action: Literal["clarify_meeting_visibility"]


Intent = Annotated[
    WorkspaceSummaryCall
    | MeetingVisibilityCall
    | KnowledgeCall
    | BriefingCall
    | PreparationCall
    | MeetingSummaryCall
    | Reply
    | Clarify
    | ProductivityIntent,
    Field(discriminator="action"),
]
intent_adapter = TypeAdapter(Intent)

READ_ONLY = {"workspace_summary", "search_knowledge", "summarize_meeting", "read_productivity"}


class AssistantPlan(StrictModel):
    steps: list[Intent] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def keep_effects_last(self):
        if any(step.action not in READ_ONLY for step in self.steps[:-1]):
            raise ValueError("Only the final step may request changes or approval.")
        return self


@dataclass(frozen=True)
class ConversationTurn:
    kind: MessageKind
    content: str


@dataclass(frozen=True)
class WorkspaceContext:
    name: str
    role: Role
    member_count: int
    visibility: Visibility


class AssistantProvider(Protocol):
    def decide(self, prompt: str, history: list[ConversationTurn]) -> object: ...


class MockProvider:
    def decide(self, prompt: str, history: list[ConversationTurn]) -> object:
        command = " ".join(prompt.casefold().split()).rstrip("?.!").removeprefix("please ")
        if command in {
            "workspace summary",
            "show workspace summary",
            "show my workspace summary",
            "who am i",
        }:
            return {"action": "workspace_summary", "arguments": {}}

        if re.fullmatch(
            r"(?:show |generate |prepare |give me )?(?:my |the )?"
            r"(?:(?:today['’]s|daily) )?(?:executive )?briefing(?: for today)?",
            command,
        ):
            return {"action": "executive_briefing", "arguments": {}}
        if command in {
            "prepare me for my upcoming project review meeting",
            "prepare my next meeting",
            "prepare me for my next meeting",
        }:
            return {"action": "prepare_meeting", "arguments": {}}
        match = PRIVACY_COMMAND.fullmatch(command)
        follow_up = history and history[-1].kind == "clarification"
        if match or follow_up and command in {"private", "workspace", "workspace members"}:
            value = match["value"] if match else command
            if value in {"private", "workspace", "workspace members"}:
                visibility = "private" if value == "private" else "workspace"
                return {
                    "action": "set_meeting_visibility",
                    "arguments": {"meeting_visibility": visibility},
                }
            return {"action": "clarify_meeting_visibility"}

        summary = re.fullmatch(r"summarize (?:the )?(?:(.+?) )?meeting", command)
        if summary:
            return {"action": "summarize_meeting", "arguments": {"title": summary[1]}}
        product_command = command_intent(command, prompt)
        if product_command is not None:
            return product_command
        if match := re.match(
            r"^(?:please )?(?:search|ask) (?:workspace )?knowledge(?: for| about)?[: ]+(.+)$",
            prompt.strip(),
            re.I,
        ):
            return {"action": "search_knowledge", "arguments": {"question": match[1]}}
        if re.search(r"\b(?:previous|past|earlier) meetings\b", command) and command.startswith(
            ("what ", "which ", "when ", "who ", "how ")
        ):
            return {"action": "search_knowledge", "arguments": {"question": prompt}}
        if command in {"hello", "hi", "hey"}:
            return {"action": "reply", "text": "Hello. " + HELP}
        return {"action": "reply", "text": HELP}


@dataclass(frozen=True)
class TurnResult:
    kind: Literal["answer", "clarification", "proposal"]
    text: str
    approval: MeetingVisibilityCall | None = None
    productivity: ProductivityIntent | None = None
    knowledge: KnowledgeCall | None = None
    briefing: bool = False
    preparation: bool = False
    workspace_tool: Literal["workspace_read", "privacy_denied", "privacy_review"] | None = None
    meeting: MeetingSummaryCall | None = None
    steps: tuple["TurnResult", ...] = field(default_factory=tuple)


class GraphState(TypedDict, total=False):
    prompt: str
    history: list[ConversationTurn]
    workspace: WorkspaceContext
    intent: Intent
    remaining: list[Intent]
    completed: list[TurnResult]
    continue_plan: bool
    result: TurnResult


def build_graph(provider: AssistantProvider):
    def classify(state: GraphState) -> dict:
        try:
            raw = provider.decide(state["prompt"], state["history"])
            if isinstance(raw, AssistantPlan):
                return {"intent": raw.steps[0], "remaining": raw.steps[1:], "completed": []}
            intent = intent_adapter.validate_python(raw)
        except ValidationError:
            intent = Reply(action="reply", text="That tool request could not be validated. " + HELP)
        return {"intent": intent, "remaining": [], "completed": []}

    def route(state: GraphState) -> str:
        intent = state["intent"]
        if isinstance(intent, WorkspaceSummaryCall):
            return "read_workspace"
        if isinstance(intent, MeetingVisibilityCall | Clarify):
            return "review_policy"
        if isinstance(intent, BriefingCall | PreparationCall):
            return "briefing"
        if isinstance(intent, KnowledgeCall):
            return "knowledge"
        if isinstance(intent, MeetingSummaryCall):
            return "meeting"
        if isinstance(intent, PRODUCTIVITY_INTENTS):
            return "productivity"
        return "reply"

    def read_workspace(state: GraphState) -> dict:
        workspace = state["workspace"]
        visibility = "workspace members" if workspace.visibility == "workspace" else "private"
        return {
            "result": TurnResult(
                "answer",
                f"You are in {workspace.name} as {workspace.role}. "
                f"Membership count: {workspace.member_count}. "
                f"Default meeting privacy: {visibility}.",
                workspace_tool="workspace_read",
            )
        }

    def review_policy(state: GraphState) -> dict:
        workspace = state["workspace"]
        intent = state["intent"]
        if workspace.role != "administrator":
            return {
                "result": TurnResult(
                    "answer",
                    "A workspace administrator can change meeting privacy.",
                    workspace_tool="privacy_denied",
                )
            }
        if isinstance(intent, Clarify):
            return {
                "result": TurnResult(
                    "clarification",
                    "Should default meeting privacy be private or workspace members?",
                )
            }
        assert isinstance(intent, MeetingVisibilityCall)
        return {
            "result": TurnResult(
                "proposal",
                "Review the meeting privacy change below.",
                intent,
                workspace_tool="privacy_review",
            )
        }

    def reply(state: GraphState) -> dict:
        intent = state["intent"]
        assert isinstance(intent, Reply)
        return {"result": TurnResult("answer", intent.text)}

    def productivity(state: GraphState) -> dict:
        intent = state["intent"]
        return {"result": TurnResult("answer", "", productivity=intent)}

    def knowledge(state: GraphState) -> dict:
        intent = state["intent"]
        assert isinstance(intent, KnowledgeCall)
        return {"result": TurnResult("answer", "", knowledge=intent)}

    def briefing(state: GraphState) -> dict:
        prep = isinstance(state["intent"], PreparationCall)
        return {"result": TurnResult("answer", "", briefing=not prep, preparation=prep)}

    def meeting(state: GraphState) -> dict:
        intent = state["intent"]
        assert isinstance(intent, MeetingSummaryCall)
        return {"result": TurnResult("answer", "", meeting=intent)}

    def advance(state: GraphState) -> dict:
        completed = [*state["completed"], state["result"]]
        remaining = state["remaining"]
        if remaining:
            return {
                "completed": completed,
                "intent": remaining[0],
                "remaining": remaining[1:],
                "continue_plan": True,
            }
        return {
            "completed": completed,
            "continue_plan": False,
            "result": completed[0]
            if len(completed) == 1
            else TurnResult("answer", "", steps=tuple(completed)),
        }

    graph = StateGraph(GraphState)
    graph.add_node("classify", classify)
    graph.add_node("read_workspace", read_workspace)
    graph.add_node("review_policy", review_policy)
    graph.add_node("reply", reply)
    graph.add_node("productivity", productivity)
    graph.add_node("knowledge", knowledge)
    graph.add_node("briefing", briefing)
    graph.add_node("meeting", meeting)
    graph.add_node("advance", advance)
    graph.add_edge(START, "classify")
    branches = [
        "read_workspace",
        "review_policy",
        "reply",
        "productivity",
        "knowledge",
        "briefing",
        "meeting",
    ]
    graph.add_conditional_edges("classify", route, branches)
    for branch in branches:
        graph.add_edge(branch, "advance")
    graph.add_conditional_edges(
        "advance",
        lambda state: route(state) if state["continue_plan"] else END,
        branches + [END],
    )
    return graph.compile()


mock_graph = build_graph(MockProvider())


def run_mock_turn(
    prompt: str, history: list[ConversationTurn], workspace: WorkspaceContext
) -> TurnResult:
    return run_graph_turn(mock_graph, prompt, history, workspace)


def run_graph_turn(graph, prompt, history, workspace) -> TurnResult:
    with tracing_context(enabled=False):
        return graph.invoke({"prompt": prompt, "history": history, "workspace": workspace})[
            "result"
        ]
