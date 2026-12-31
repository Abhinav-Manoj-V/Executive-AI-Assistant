# Proposed architecture

## Phase 10 runtime refinement

The existing modular Next.js, FastAPI, PostgreSQL, Qdrant, LangGraph and n8n architecture stands. The local Ollama route handles recognized bounded commands through the validated deterministic planner and invokes the actual model for other local planning and generation. All side effects still travel through the existing authorization and approval services. The workflow page fetches authorized history, notifications and the selected detail concurrently with a single refresh in flight.

The submitted figures remain unmodified. Their generic external-service actor maps to implemented Google/Microsoft adapters, local fixtures and deferred optional connectors. Their proposed single OAuth path is represented by local login plus optional independent provider grants. The ER decomposes to PostgreSQL identity, business, lifecycle and approval tables, with Qdrant serving the rebuildable semantic index. See [the final trace](requirements-traceability.md).

## Phase 9H runtime integration

The executive selects a data source in Assistant or Workflows. Assistant sends typed tool plans through LangGraph. FastAPI checks the selected application, workspace capability and scoped OAuth grant before fetching records or building a live proposal. Assistant stores a count and a link for connected reads. The Integrations view renders the provider records using current grants.

n8n publishes four queue ticks with its restricted PostgreSQL role. The worker resolves each eligible workspace membership and snapshots permitted capabilities and connection IDs. The briefing reads the connected primary calendar and important mail. Preparation reads the next eligible event, relevant mail, and scoped knowledge. Follow-up prepares a local draft and routes an executive’s submitted draft to the live approval ledger. Reminders combine connected-calendar events with local due items and use in-app delivery. Sensitive external writes dispatch through the existing individual approval endpoint.

Connected workflow mode is chosen by `WORKFLOW_PROVIDER` for schedules and by the executive for manual runs. A failed provider call produces a failed run and a visible retry. The designated mock mode remains available for offline rehearsal. [Setup and evidence](testing.md)

Reviewed against report §4.1, Fig. 4.1 (printed p. 20), and Figs. 4.3–4.5 (pp. 26–30). See [academic review](academic-review.md) for figure-level reconciliation. Implementation choices are proposed for approval.

```mermaid
flowchart LR
  U[Browser] --> F[Next.js App Router]
  F --> S[Session and authorization]
  S --> A[FastAPI application services]
  S <--> O[External OIDC identity provider]
  A -->|audio| V[Whisper transcription]
  V -->|reviewed transcript| G[LangGraph]
  A -->|text| G
  A -->|result and status| F
  G --> L[Configurable LLM provider]
  G --> T[Validated business tools]
  T --> P[(PostgreSQL)]
  T --> R[Authorized RAG]
  R --> Q[(Qdrant)]
  R --> P
  T --> I[Mock or live connectors]
  G -->|registered workflows| A
  N[Self-hosted n8n] <--> A
  A --> J[Valkey and Celery job runner]
  J --> P
  J --> X[Local document and audio files]
```

The browser uses a single localhost origin, with Next.js proxying API calls. A host-only HttpOnly session cookie with CSRF protection authenticates the user. FastAPI checks workspace membership, role and resource ownership on every operation. Direct API use, if enabled for development, has a constrained CORS allowlist. Admin audit reads are workspace-scoped. Provider tokens stay encrypted on the server. Application password sign-in supports independently functioning localhost accounts. Registration creates an owned personal workspace and an Executive membership. With Google OAuth configured, verified provider sign-up and sign-in issue the same local session through a stable provider subject. Gmail, Calendar and Graph consent uses separate authorization. Workspace administrators can change the existing meeting confidentiality policy and view recent scoped audit entries. Audit & Activity uses the existing PostgreSQL audit trail. Workspace owners with the Executive role see sanitized workspace activity. Non-owner Executives see their own events in the active workspace. Administrators see scoped account, permission and security activity with business references withheld. Report, export and detail reuse the same scope. n8n enqueues ticks through its restricted role, and the authorized worker records workspace outcomes with durable run IDs.

Onboarding progress belongs to the application account. Connected Applications preferences and grants belong to the workspace and user. Browser-bound, one-time OAuth state also binds live consent to its original session, workspace and application. A catalog entry can be mock, disconnected, unavailable or live. Mock selections create no token rows. Successful inbox and calendar reads update sync evidence for the active grant. Drive and Tasks can request scoped authorization when configured. Their data operations are scheduled separately.

**Text and voice.** Record authorized microphone audio in the browser, send a bounded upload for transcription, present the transcript for editing, then submit it through normal chat. Persist ordered messages per session. LangGraph resolves intent, validates tool arguments and either requests clarification, reads data or produces an approval proposal. The LLM receives only useful authorized context and tool results. The client can read a saved reply using a local browser voice, with the Windows speech engine available through localhost when a local browser voice is unavailable.

**External write.** Persist a versioned proposal, display target and exact payload, and record approve/reject/edit. An edit supersedes the old version. The executor rechecks privileges and claims the action atomically using a unique execution key. It records the external result and correlation ID. If a provider write times out with uncertain outcome, mark it for reconciliation before another attempt. For email APIs without reliable dedupe, require operator review when a send cannot be confirmed. Audit records must preserve outcome without exposing secrets or full private content.

**Knowledge.** Parse and normalize documents into chunks with stable provenance. Queue index changes from PostgreSQL. Write vectors to Qdrant with workspace, resource, version and visibility payloads. Recheck current source authorization and version in PostgreSQL before exposing context or citations. Invalidation or deletion suppresses search results immediately through the metadata gate, then vector cleanup follows. A background retry can repair stale indexing. Grounded answers cite authorized document segments and return a no-evidence response when appropriate.

**Workflows.** n8n triggers schedule ticks and authenticated internal endpoints. PostgreSQL holds unique schedule keys, workflow state, retry records, notifications and review checkpoints. FastAPI runs business operations through the same service and approval rules as interactive use. Post-meeting steps resume from persisted step state. Keep transcript bodies and provider tokens out of n8n execution logs. Use Celery with Valkey for asynchronous work such as transcription and indexing, with PostgreSQL as the durable source of job outcomes, leases and deduplication. Pass record IDs to workers and recheck current access when a job runs.

**Local runtime.** Use Docker Compose for PostgreSQL, Qdrant and n8n. Use named volumes. Run frontend and API as local development processes initially, with loopback bindings for any published ports. Split optional ML dependencies from the lightweight base environment and load models on demand. The demonstration uses the same app and APIs with deliberately selected provider settings.

## Planned boundaries

| Layer | Responsibility |
|---|---|
| Next.js | Presentation, navigation, accessible forms, real API state and audio capture |
| API and service modules | Request contracts, authorization, approval, business operations and audit |
| LangGraph and provider adapters | Model reasoning, candidate tool routing and bounded context |
| Repository and indexing modules | Scoped persistence, schema, index jobs and reconciliation |
| n8n | Schedules and documented workflow triggers |
| External connectors | OAuth tokens, provider contracts, rate limits, provider errors and remote correlation |

Map the DFD stores to PostgreSQL for D1 users/policies, D2 tasks/workflows and D5 audit, PostgreSQL metadata plus local file storage for D3 documents/transcripts, and Qdrant for D4 vectors. Keep n8n, worker and administration endpoints scoped to local services and separate from third-party integrations. See [decisions](decisions.md) for the environment and integration scope gates.

## Phase 3 assistant turns

FastAPI loads the latest scoped conversation messages and current workspace context. The provider returns a typed intent that the LangGraph classifier validates before routing to a read, a response, or a review proposal. LangGraph passes intent and result within one turn. PostgreSQL persists conversation history and review state across restarts. The mock provider uses no hosted inference or tracing.

The workspace summary reads current workspace data. The meeting privacy tool produces a pending review. A separate authenticated approval endpoint checks the exact version and current role and applies the same policy service used by the administrator dashboard. The approval receipt is committed with the policy and audit record. This flow is the local acceptance case for later tool adapters. [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api).

## Phase 4 productivity flow

Mock email and calendar providers read and write scoped PostgreSQL records. Direct UI actions and LangGraph tools call the same productivity services. Email send and calendar create/update/cancel enter the approval service as typed proposals. Approving a calendar write acquires the workspace lock and checks availability and the reviewed revision again. Email send appends to the mock Sent folder and thread inside the local approval transaction. The assistant can also save a local task or reminder from an explicit typed command.

Tasks and reminders use the current account’s configured time zone for naive local input and store canonical UTC values. Ambiguous or nonexistent local times require a valid time or explicit offset. Dashboard and productivity screens read pending reminders and overdue tasks from PostgreSQL. Scheduled notification delivery belongs to the workflow phase.

## Phase 5 voice flow

The browser starts MediaRecorder after the user grants microphone access and stops its tracks when recording ends. The user explicitly requests transcription. Next.js forwards a size-bounded audio stream to the same-origin, authenticated FastAPI endpoint. PyAV decodes the recording to 16 kHz mono and faster-whisper reads the locally cached Base weights for CPU INT8 inference. Audio and intermediate transcript text stay in memory. The edited text enters PostgreSQL through the normal assistant message endpoint when the user sends it.

The client selects only installed browser voices marked as local. If a local voice is unavailable or fails, FastAPI checks ownership of the saved assistant reply and can synthesize an in-memory WAV through the Windows desktop speech engine. Transcription and Windows synthesis each accept one active request. Phase 5 introduces no database migration.

[MediaRecorder](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [SpeechSynthesis](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis)

## Phase 6 meeting processing

The meeting owner creates a record in the active workspace and attests to participant consent for each audio import. FastAPI validates media signatures and bounds, writes files under the ignored storage directory using generated IDs, and records the digest and queue state in PostgreSQL. Notes and transcript imports use UTF-8. Local Whisper transcribes audio and records segment timings. The deterministic extractor selects source lines for the summary, discussions and decisions and proposes actions. It leaves missing owners and deadlines unset.

Celery Beat schedules queue sweeps through local Valkey. PostgreSQL holds job state and the worker uses a per-source advisory lock. A process exit releases its lock so a new worker can resume an interrupted source. The worker checks the uploader's current membership before reading and again before publishing results. The local polling command uses the same claim and storage logic. Review decisions and task/reminder creation commit together. Confidential source reads are workspace-scoped and only the owner can mutate meeting data or see their linked tasks.

[Celery Redis transport](https://docs.celeryq.dev/en/latest/getting-started/backends-and-brokers/redis.html) · [Valkey 8.1](https://valkey.io/download/8.1/)

## Phase 7 local retrieval

The worker parses supported uploads and snapshots permitted internal sources, then chunks normalized text with LangChain and embeds it with the official all-MiniLM-L6-v2 ONNX model. PostgreSQL owns source bytes, lifecycle state, text and locators. Qdrant stores vectors and workspace, owner, document, visibility and revision metadata. Queries apply a Qdrant scope filter before PostgreSQL checks current source permissions and the indexed revision.

The default answer provider ranks exact excerpts and abstains when strong matching evidence is absent. Optional local Ollama evidence selection receives only those excerpts and returns identifiers validated by the server. Source text is never passed through the Assistant command router. Chat stores opaque source IDs and excerpt offsets and resolves them under current permissions on every read.

Re-indexing hides the prior revision during rebuilding. Removal clears the stored bytes and chunks immediately, then the worker deletes vectors. PostgreSQL advisory locks serialize each indexing job and allow recovery when the worker exits. Pending deletes are retried while Qdrant is unavailable. [Qdrant filtering](https://qdrant.tech/documentation/search/filtering/) · [Sentence Transformers ONNX guidance](https://github.com/huggingface/sentence-transformers/blob/main/docs/sentence_transformer/usage/efficiency.rst)

## Phase 8 scheduled workflows

n8n publishes manual and scheduled triggers. The nodes enqueue a kind and minute through one restricted PostgreSQL function on the Compose network. The process does not need access to the FastAPI loopback listener or business tables. Celery sweeps, or the single-process local worker, consume the tick and generate scoped runs from current memberships. Stable run keys deduplicate daily summaries, calendar events and meeting sources. Notification keys deduplicate occurrences even across worker restarts.

Workflows and step status commit with their local effects. A retry resumes the persisted record. Preparation recomputes meeting context under current permissions and resolves stored citation offsets through the existing Knowledge authorization gate. Post-meeting runs wait for Phase 6 processing and action review before drafting follow-up email and indexing a private summary. Email remains on the existing versioned mock approval path. n8n payloads never include transcript text or email addresses.

## Phase 9 provider boundary

Google and Entra use OAuth authorization code with S256 PKCE and one-time, browser-bound state. Google sign-in links a verified subject to an existing local user. Provider tokens are authenticated-encrypted at rest, refreshed server-side and scoped to the connected user and workspace.

Live email and calendar actions use their own exact review records. An approved request commits a dispatch claim before the provider call. An uncertain outcome is visible and requires manual provider reconciliation before a new request. Hosted Assistant uses the Responses API with structured output and a separate allowlist for local reads. Approval and remote provider dispatch stay outside hosted inference.

## Phase 9C executive authorization

OAuth authorizes the external application account. Internal capability grants specify what the assistant and its workers can access in a workspace. A separate exact approval authorizes each sensitive operation. Only the recorded workspace owner can manage grants. Private approvals retain their existing actor and resource scope. The administrator's default policy endpoint remains independent.

FastAPI records capability requests before doing protected interactive work. LangGraph tools use the same checks. Scheduled ticks skip unauthorized workspaces, and workers recheck permissions before running or publishing results. RAG checks the Knowledge capability before vector retrieval and when resolving existing citations. Exact local and live proposals capture the current grant versions. PostgreSQL serializes policy decisions with execution and the live ledger claims an approved operation before dispatch. [OWASP transaction authorization](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html)
