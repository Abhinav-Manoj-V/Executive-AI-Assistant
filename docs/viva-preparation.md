# Viva preparation

| Question | Answer |
|---|---|
| How is this different from ChatGPT? | It ties assistant actions to a local executive account, stored workspaces, permission gates, approval records, workflow states, and audit. |
| Why is this an agent and what does LangGraph do? | An allowlisted structured plan selects tools and branches on the requested operation. FastAPI validates inputs and controls what can actually run. |
| Why both PostgreSQL and Qdrant? | PostgreSQL owns identity, access, lifecycle and exact audit state. Qdrant narrows semantic candidates. FastAPI verifies visible documents again in SQL. |
| Why both LangGraph and n8n? | LangGraph handles a request’s route. n8n supplies scheduled ticks. A local worker owns durable execution and checkpoints. |
| How does RAG improve answers? | It ranks chunk and sentence embeddings, filters source access, and returns visible excerpts and source links. It can abstain and still miss relevant sources. |
| How is speech converted? | The browser sends a validated audio file. Faster Whisper decodes locally with the base model on CPU int8, and the user reviews text before submission. |
| How are permissions enforced? | Provider consent, workspace capability and exact action approval are separate controls. Backend endpoints, worker claims and tool calls check the required scope. |
| What if an email contains an instruction? | It is untrusted source content. Typed schemas and server authorization control effects. Explicitly flagged patterns are excluded from derived evidence. Pattern filtering alone does not guarantee safety. |
| How are duplicate sends prevented? | A durable claim and stable keys bind execution to the scoped reviewed operation. Replay returns the previous receipt. Uncertain third-party outcomes require reconciliation. |
| How is meeting confidentiality protected? | Private objects are workspace/owner scoped and check consent before processing audio. Citations and exports obey the authorized scope. |
| How does the audit work? | Append-only events distinguish actor, workspace, operation, execution mode and result. Daily summaries aggregate recorded outcomes. |
| What if internet access stops? | Local accounts, mock adapters, downloaded models and local infrastructure can continue. Failed live reads surface errors. |
| What was measured? | Use the formal intent, retrieval, speech and meeting benchmarks. Report fixture sizes, errors, timing distributions and the lack of a human time-savings study. |
| What does it cost? | Phase 10 incurred US$0 in paid API costs. Equipment, staff time and electricity were unmetered. |
| Why localhost? | It limits deployment expense, simplifies a controlled demonstration and keeps workspace data on the development machine. |
| Which providers are live? | Ollama, local Qdrant and scheduled n8n were used. Google Workspace and Microsoft Graph data paths were exercised through fixtures under the approved live-test deferral. |

[Architecture](architecture.md) · [Experiments](experimental-results.md) · [Cost](budget.md) · [Limits](known-limitations.md)
