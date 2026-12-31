# Development plan

Each phase starts with a review of its requirements, affected files and dependencies. Verify its exit gate, update project records with evidence, and ask for approval before moving to the next phase. The schedule is a planning estimate assuming parallel work within each approved phase and timely approvals, account access and machine setup.

| Phase | Work and affected areas | Exit gate | Planned elapsed time |
|---|---|---|---|
| 0 Requirements | Brief, environment, original budget, both PDFs and seven academic figures reviewed. Trace matrix, plan and costs reconciled. | Team approved the Phase 0 baseline and authorized Phase 1. | Complete |
| 1 Foundation | Local Git, Next.js/App Router with Tailwind, shadcn/ui and Lucide, FastAPI and tooling, Compose, PostgreSQL, Qdrant, n8n, environment examples, Alembic and health checks. | Complete. Migration, all-service readiness and UI-to-API checks passed. | Complete |
| 2 Identity/dashboard | Local sign-in and sessions, workspace roles, settings, policy and audit views, a data-backed dashboard, and optional Mailpit capture. | Complete. Login/logout, role and policy enforcement, workspace isolation and desktop/mobile routes verified. | Complete |
| 3 AI assistant | Persistent conversations, mock provider interface, typed tools, LangGraph, versioned approvals and assistant UI. | Complete. Persistence, clarification, invalid arguments, scope and concurrent approval tests passed. | Complete |
| 4 Productivity | Scoped mock inbox, approved mock sends and calendar changes, and PostgreSQL tasks and reminders. | Complete. Email, calendar, task, reminder and approval flows verified through the UI and assistant. | Complete |
| 5 Voice | MediaRecorder, local faster-whisper, editable transcript and local speech synthesis. | Complete. Verified browser capture, offline transcription, explicit Send and Windows fallback playback on localhost. | Complete |
| 6 Meetings | Scoped records and uploads, consent, offline transcription, extractive summaries, source evidence, task and reminder review, and a Valkey-backed Celery worker. | Complete. Local audio and text workflows, confidentiality, review and worker restart verified. | Complete |
| 7 RAG | Document parsing, authorized source import, LangChain chunking, local MiniLM, PostgreSQL and Qdrant retrieval with source citations. | Complete. Local authorized ingestion, retrieval, abstention, re-index, removal and evidence links verified. | Complete |
| 8 Workflows | Local n8n schedules, daily and pre-meeting briefs, post-meeting follow-up, notifications, durable steps and retry UI. | Complete. Verified manual and scheduled triggers, restart and retry, deduplication, and approval gates. | Complete |
| 9A Registration and account management | Local self-registration, personal workspace ownership, Executive membership, profile/password management, a setup landing, optional Google sign-in and sign-up, security audit events, and localhost test-inbox verification and password recovery. | Verify authentication, duplicate handling, privilege boundaries, isolation, migration compatibility, and desktop/mobile flows. Completed on localhost with synthetic Google responses. | Complete |
| 9B Guided onboarding and connected applications | Persist welcome, optional connections, permission review and completion. Add the application catalog and scoped mock and OAuth grants, status, expiry and audit. | Complete on localhost. Verified resume, dashboard routing, optional applications, workspace scope, consent and refresh contracts. | Complete |
| 9C Executive permissions and Approval Centre | Separate OAuth grants, internal capabilities and individual approval. Add owner-controlled permissions, scope-aware enforcement and unified review of existing approvals. | Verified denial, revocation, expiry, edits, access isolation, workflow enforcement and once-only execution on localhost. | Complete |
| 9D Daily Audit Trail and AI Activity Monitoring | Extend the existing append-only audit trail with executive and scoped administrator reports, time-zone filters, daily AI summary, CSV and printable exports. | Verify outcomes, append-only enforcement, confidentiality, workspace isolation and authorized exports. | Complete on localhost |
| 9E Real LLM integration | Preserve mock mode. Add local Ollama and configurable hosted OpenAI, bounded typed plans, workspace-scoped grounding, usage limits and audit. | Verify local model calls and all developer regressions. Hosted calls require separate approval and credentials. | Complete on localhost |
| 9F Real Google Workspace integrations | Extend Google OAuth, Gmail, Calendar and read-only Drive on localhost. Preserve mock and Microsoft paths. | Verify scoped consent, security, approval, browser and regression behavior. Live acceptance requires a configured dedicated Google demo account. | Approved |
| 9G Microsoft Graph and remaining external integrations | Add Outlook inbox, search, conversations, drafts and reviewed mail. Check primary-calendar conflicts before reviewed event writes. Trace additional connectors and verify scoped consent. | Pass local contract, security, and browser regressions. Microsoft demo-account verification is deferred until after the rest of the project is complete, per the project owner. | Approved |
| 9H Complete live system integration and verification | Link Assistant and the four n8n workflows to the existing provider, permission, approval and audit services. Verify localhost, offline demo mode and approved real operations. | Complete the local regression and record real evidence and owner-approved live-test deferrals. Phase 10 starts on separate approval. | Approved |
| 10 Final testing, optimization and demonstration | Reconcile A–J traceability, functional/security/evaluation evidence, optimize measured bottlenecks, improve demo UI and prepare Windows startup and viva. | Local acceptance and twelve-scenario rehearsal, actual metrics, documented evidence gaps and owner acceptance. Google/Microsoft live tests are explicitly deferred. | Local release candidate |

The Phase 9 adapter contracts from the earlier plan are already in the checkout and covered by synthetic tests. The revised sequence schedules account management, onboarding, workspace permissions, and audit management before Phase 9E live acceptance. Every Phase 9 subphase requires explicit approval. The team authorized Phase 9H. Phase 10 remains a separate approval gate.

## Four-member distribution

| Suggested owner | Primary responsibilities | Reviews and viva topic |
|---|---|---|
| Member 1 | Frontend shell, dashboard, provider settings, assistant UI, MediaRecorder and Playwright | Review API contracts with Member 2. Explain UI and voice flow. |
| Member 2 | FastAPI services, SQLAlchemy/Alembic, identity, roles, tasks, audit and approval transactions | Review integration state with Member 4. Explain persistence, authorization and idempotency. |
| Member 3 | LangGraph, model providers, Whisper, meeting extraction, embeddings, Qdrant retrieval and quality tests | Review source handling with Members 1 and 2. Explain reasoning, transcriptions and RAG. |
| Member 4 | Compose, seed/data reset procedure, n8n workflows, integration adapters, OAuth and demo scripts | Review connector scopes/approvals with Member 2. Explain scheduling and provider reliability. |

Assign names at Phase 0 close. Every owner keeps their tests and module documentation current. Reserve cross-review before phase approval and rotate the operator for each demo rehearsal.

## Proposed repository layout

```text
E:\Project 2
  AGENTS.md  README.md  .gitignore  .env.example  docker-compose.yml
  frontend/
  backend/
    app/
      api/ core/ models/ schemas/ repositories/ services/
      agents/ integrations/ rag/ workflows/
    alembic/
    tests/
  infrastructure/n8n/
  scripts/
  sample-data/
  tests/e2e/
  docs/
```

This is the planned end state. Add directories when their phase needs them. The supplied academic PDFs and approved budget strategy are currently at the project root. Keep them at those paths to preserve the reviewed source links. Figure 4.7 covers the report design schedule. The plan above covers application delivery.

## Phase 1 entry conditions

The team approved the Phase 0 baseline and authorized Phase 1. The team started Docker Compose from Windows PowerShell. The migration and localhost checks passed. Phase 2 awaits separate team approval. No live credentials, data subscriptions or cloud hosting are required for foundation work.
