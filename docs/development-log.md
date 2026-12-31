# Development log

## 2026-12-11 — Phase 0

- Inspected E:\Project 2, the provided prompt attachment and the local toolchain.
- Confirmed that the starting directory contained no Git metadata or project files, and the PDFs and budget file were unavailable.
- Prepared preliminary traceability, architecture and schema, phase and team plan, environment, costs, testing and demo documentation from the master prompt.
- Recorded the Docker engine connection failure and the WSL access-denied result for follow-up.
- Requested the original PDFs and optional budget file. Academic diagrams, source alignment and any resulting architecture decisions remain open.

## 2026-12-11 — Phase 0 closeout

- Located the source files at the project root. Reviewed the abstract, detailed report and existing budget strategy.
- Used pdfinfo and pypdf for page counts and text. Used pdftoppm for visual inspection of Figures 4.1–4.7 and higher-detail crops of architecture, DFD Level 2 and ER labels.
- Reconciled the requirements, architecture, ER mappings, schedule, API and test plans, phases, and costs. Added an academic review with source locators and actor/process/store mappings.
- Retained the supplied timing, integration and spending decisions as planning constraints. Documented the additional team approvals for scope and the foundation gate.
- Application implementation, runtime installs and paid services are outside this Phase 0 closeout.

- Static documentation checks passed for 15 planning files, 29 local links, 35 unique traced requirements and seven figure references. SHA-256 checks confirmed both PDFs and the budget source were unchanged. The Phase 1 scaffold was absent.

## 2026-12-11 — Phase 1 foundation

- Initialized local Git and added pinned Next.js/React/Tailwind, the shadcn/ui card, a service status page, FastAPI/Pydantic configuration, SQLAlchemy workspace metadata, and an Alembic revision.
- Added Docker Compose for PostgreSQL, Qdrant and n8n, generated a Git-ignored local environment, and documented startup and acceptance checks.
- Ran Docker Desktop and CLI checks, `docker compose config --quiet`, `alembic upgrade head --sql`, the real Alembic migration and schema check on disposable PostgreSQL, Pytest, Ruff, pip dependency checks, ESLint, TypeScript, a Next.js production build and two Playwright checks.
- The service page reads actual backend status and displays unavailable dependencies.
- Docker Desktop's engine pipe access remains blocked from this shell. The full Compose verification is pending. Phase 2 work has not started.

## 2026-12-11 — Phase 1 verification and closeout

- Verified the user-started Compose project in Docker Desktop and reached all three published loopback services. Applied Alembic revision `20261211_0001` to Compose PostgreSQL and confirmed schema parity.
- Fixed PostgreSQL readiness on Windows by querying with the synchronous Psycopg driver in a worker thread. The HTTP service probes remain concurrent. Added a regression test for the PostgreSQL probe through a live application event loop.
- Ran Ruff, Alembic verification, eight backend tests, and both Playwright profiles with all services required. FastAPI returned HTTP 200 and all three dependency states were ready.
- Phase 1 passed its exit gate. Phase 2 awaits team approval.

## 2026-12-11 — Phase 2 closeout

- Applied Alembic revision `20261211_0002` for local identity, checked workspace roles, sessions, default meeting privacy and audit activity.
- Implemented terminal-based account provisioning, local sign-in/logout, workspace switching, personal time zones, administrator policy changes and a database-backed workspace dashboard.
- Ran Ruff, Alembic migration and schema parity checks, eleven backend tests and four desktop/mobile Playwright tests against the localhost Compose services. Next.js production build, TypeScript and ESLint passed. The normal project database reports all dependencies ready.
- Checked the optional Mailpit Compose profile and verified SMTP capture with the same Mailpit release running natively on localhost.
- Phase 2 passed its exit checks. Phase 3 awaits team approval.

## 2026-12-11 — Phase 3 closeout

- Added the localhost assistant, PostgreSQL conversations and messages, and LangGraph routing with validated tool inputs and a deterministic mock provider.
- Implemented a workspace summary tool and a meeting privacy proposal. Administrators can edit, reject or approve a proposal. Editing supersedes the previous version. Approval applies the stored value and records the outcome in the same transaction.
- Ran Ruff, pip dependency checks, the Next.js production build, ESLint and TypeScript, sixteen backend tests and six browser tests. The disposable PostgreSQL verifier confirmed private history, approval authorization and repeat-safe execution.
- Applied migration `20261211_0003` to the project database and verified all Compose services ready. Phase 4 awaits team approval.

## 2026-12-11 — Phase 4 closeout

- Added scoped mock mail, calendar, tasks and reminders, sample data, productivity pages, dashboard summaries, and assistant tools.
- Extended the approval service with typed payloads for simulated sends, calendar operations and task removal. Calendar writes check conflicts again after approval. The migration preserves Phase 3 approval data.
- Ran Alembic migration and schema validation, Ruff, Next.js production build, ESLint, TypeScript, twenty backend tests and eight Playwright checks. The verifier cleaned up its disposable database.
- Applied revision `20261211_0004` to the localhost project database. All three Compose dependencies reported ready. Phase 5 awaits team approval.

## 2026-12-11 — Phase 5 closeout

- Added short microphone capture, an explicit transcription step and an editable draft in Assistant. Sending the draft uses the existing conversation and approvals flow.
- Cached and verified the pinned local Whisper Base weights. The browser prefers a local speech voice and can play a saved reply through the Windows speech fallback.
- Verified 30 backend tests and 12 desktop/mobile browser tests, including Chromium recording from synthetic speech and playback from the Windows speech engine. Lint, TypeScript, the production build and localhost readiness checks passed. Phase 5 required no database migration.
- Phase 6 awaits explicit team approval.

## 2026-12-11 — Phase 6 closeout

- Added meeting history with recurring series, owner-controlled privacy, consent-based audio capture and imports, text imports, local storage and source-linked Whisper transcription and extraction.
- Added a durable worker backed by PostgreSQL and a Valkey/Celery run mode. Verified that a replacement worker resumes a source after termination of the process holding its lock.
- Connected reviewed actions to existing personal tasks and reminders. Verified workspace isolation, repeated uploads and approval requests, and linked task status.
- Applied revision `20261211_0005`. The production build, ESLint, TypeScript, Ruff, pip check, Alembic schema parity, 33 backend tests and 14 browser tests passed. PostgreSQL, Qdrant, n8n and Valkey responded on localhost.
- Phase 7 awaits explicit team approval.

## 2026-12-11 — Phase 7 closeout

- Implemented local parsing for PDF, DOCX and text and scoped imports for email, meeting transcripts and summaries, and conversations. Added a pinned offline MiniLM cache and durable Qdrant indexing jobs through the existing background worker.
- Added exact citations and abstention in Knowledge and the typed Assistant search flow. Chat stores source identifiers and offsets and checks current access on every read.
- Verified 36 backend tests and 16 Playwright tests across desktop Chromium and mobile emulation. Checked import boundaries, stale-vector suppression, deletion during indexing, citation revocation and the optional Ollama adapter contract. End-to-end runs used the local extractive provider.
- Applied migration `20261211_0006` and verified no schema drift, readiness and scratch database/vector collection cleanup. Phase 8 awaits explicit team approval.

## 2026-12-11 — Phase 8 closeout

- Published four local n8n workflows and confirmed each manual execution and recurring schedule wrote a tick to PostgreSQL. The trigger credential cannot read application tables.
- Implemented scoped daily briefings and meeting preparation with source citations, plus post-meeting checkpoints for processing, action review, draft approval and private indexing.
- Added in-app due reminders, overdue tasks and upcoming meeting alerts with durable occurrence keys. Added run history, retry controls, dashboard links and the Assistant briefing command.
- Applied migration `20261211_0007`. Confirmed readiness, 39 passing backend tests, 18 passing desktop/mobile browser tests, and cleanup of the disposable database and collection. Phase 9 awaits explicit team approval.

## 2026-12-12 — Phase 9 localhost implementation

- Implemented Google browser-bound PKCE linking and sign-in to existing local roles. Added workspace-scoped encrypted Gmail, Google Calendar and Graph connections with server-side refresh.
- Added a separate Integrations interface for live reads and exact email/calendar approvals. The worker-free dispatch claim persists before contacting a provider so retrying an uncertain approval cannot repeat an external write.
- Added the configurable OpenAI Responses adapter for validated Assistant reads and general responses. Hosted inference stays disabled in the project configuration.
- Applied migration `20261212_0008`. The production frontend build, TypeScript, ESLint, Ruff, Alembic schema check, 41 backend tests and 20 browser tests passed.
- Google, Microsoft and hosted OpenAI end-to-end tests remain pending demo credentials and authorization. Phase 10 has not started.

## 2026-12-12 — Phase 9A closeout

- Revised the phase plan to include self-registration, guided onboarding, workspace permission management and audit management ahead of live provider acceptance.
- Added Login and Sign up, atomic personal Executive workspace registration, profile and password settings, credential-version session revocation, account and denial audit events, and the Workspace setup landing. Preserved existing provisioning and role checks.
- Reused the Google OAuth callback and browser-bound PKCE flow for identity-only sign-up. Google subject binding rejects automatic linking to an existing email. Mock providers remain the project defaults.
- Ran the isolated verifier with meetings, knowledge, workflows, voice and synthetic integrations enabled. 46 backend tests, 20 existing browser regression checks and all four focused account checks passed. Corrected an initial test fixture secret type, an outdated migration-head assertion and browser locators and navigation waits. Credential forms use POST and disable inputs until hydration.
- Applied migration `20261212_0009`, confirmed existing users and role counts were retained, verified readiness and schema parity, and removed disposable test state.
- Guided onboarding awaits Phase 9B approval. Google needs registered OAuth credentials for a live test.

## 2026-12-12 — Phase 9A password recovery addendum

- Added optional Mailpit verification and password recovery for `@example.test` accounts. The SMTP connection stays on loopback and delivery does not use a paid service.
- Reset requests have a uniform response. Tokens are hashed, short-lived, and single-use. Resetting a password invalidates all old sessions without signing the browser in. Confirmation uses the existing password policy and same-origin protection. Verification requires an active session for the intended account.
- Applied migration `20261212_0010` and verified preserved account counts and schema parity. The backend run reported 45 passed and 4 opt-in feature checks skipped. 10 focused browser tests passed on desktop/mobile Chromium, including the real SMTP recovery link flow.
- Phase 9B still awaits explicit approval.

## 2026-12-12 — Phase 9B closeout

- Replaced the setup placeholder with persisted welcome, optional applications, permission review and completion. Returning pending users resume their saved step. Completed and previously provisioned users open the dashboard.
- Added Connected Applications under Settings for Gmail, Google Calendar, Drive, Outlook, Microsoft Calendar and Google Tasks, with deferred connector entries. Per-application OAuth is isolated by account and workspace. The existing provider bundles, live approvals and Google sign-in keep working.
- Added independent mock selections, scoped consent, reconnect/disconnect, expiry and refresh status, sanitized connection errors, successful read timestamps and audit events. Drive and Tasks data operations and real demo-account acceptance remain pending.
- Applied migration `20261212_0011` and verified preserved account and grant IDs, database schema parity, readiness and disposable test cleanup. Ruff, ESLint, TypeScript, the production build, 51 backend tests and 30 desktop/mobile Playwright tests passed on localhost.
- OAuth used synthetic provider responses. Phase 9C awaits explicit approval.

## 2026-12-12 — Phase 9C implementation and verification

- Added default-deny workspace capability grants and permission requests. The recorded Executive owner grants, denies and revokes access. Workspace administrator policy and audit responsibilities remain available.
- Extended the existing local and live ledgers with exact reviewed versions, grant snapshots, expiry, failure receipts and live editing. Added the Approval Centre, meeting edit approvals, document sharing and document deletion reviews.
- Enforced permissions on FastAPI operations, LangGraph tools, RAG access and indexing, meeting source processing, and n8n schedule and workflow execution. Pending business actions with stale capability versions cannot dispatch.
- Verified migration `20261212_0012` and schema parity on disposable PostgreSQL. The full backend run passed 54 tests and the final focused backend run passed 10. All 32 distinct desktop/mobile browser scenarios passed across runs. The full run passed 27. The final focused run passed all eight checks after correcting case-sensitive selectors and hardening the onboarding buttons before hydration. This covered all five earlier failures.
- Resolved the PostgreSQL host-port conflict by moving this checkout to `55432` in `.env` while retaining the existing Compose volume. Applied `20261212_0012`, verified schema parity and unchanged account, workspace, membership and approval counts, and confirmed API readiness and protected Phase 9C routes. Phase 9D awaited explicit approval at this point.

## 2026-12-12 — Phase 9D Audit & Activity

- Extended the existing workspace audit trail with structured outcomes, safe references and error codes, and database append-only protection. Added an executive timeline, date and activity filters, daily outcome counts, CSV, and printable reports. Restricted administrator reporting to scoped account, security, and permission records.
- Recorded assistant, workflow and provider outcomes using existing operation boundaries. Pending, approved, rejected, denied, failed and unconfirmed events are distinct from confirmed completions. Audit rows exclude message text, prompts, tokens, and model reasoning.
- Applied `20261212_0013` to Project 2 PostgreSQL with preserved audit, account and workspace counts. Verified readiness and recent deliveries for the four n8n schedules.
- Shortened the password reset account-lock window exposed by the concurrent-link regression. The final validation and consumption remain under the same lock.

## 2026-12-12 — Phase 9E Real LLM Integration

- Added budgeted loopback Ollama and optional OpenAI structured calls while retaining the deterministic provider. LangGraph validates bounded plans and hands them to existing scoped tools and approval gates. Hosted planning uses bounded user-authored context. Private meeting, Knowledge and briefing evidence stays on the local side.
- Added durable usage reservations, reported tokens, safe timeout and rate-limit handling, and linked model events in the existing audit trail. Persisted meeting answers honor later access revocation on read and playback.
- Applied migration `20261212_0014` with preserved user, workspace and audit counts. Verified three actual local Qwen calls, a draft awaiting approval, duplicate request reuse and token monitoring. The workstation used the CPU-only Docker runner. Hosted API use remains outside this verification.

## 2026-12-13 — Phase 9F Google Workspace

- Extended the existing OAuth and approval paths with Gmail search and threaded replies, primary-calendar availability checks before create and update, and authenticated read-only Drive retrieval. Added a confirmed Google revocation action and retained the mock providers.
- Kept grants scoped to the local identity and active workspace. OAuth tokens are encrypted, provider responses determine refresh and execution outcomes, and the audit log records metadata without storing private message bodies or credentials.
- Passed the isolated backend and browser regression across full and focused runs. Confirmed the configured Google client reaches Google's sign-in entry. Authenticated demo-account acceptance remains pending consent. See [Google Workspace setup](google-workspace.md) and [verification](testing.md).

## 2026-12-13 — Phase 9G Microsoft Graph

- Added inbox search, conversation retrieval, local reply drafts, approved Outlook replies, and Microsoft Calendar availability and conflict checks. The existing Connected Applications grants, encrypted tokens, workspace capabilities, approval ledger and audit trail remain the enforcement points. No schema migration was required.
- Reviewed the submitted report and Figures 4.3–4.4 against INT-02 through INT-04. The [connector scope matrix](connector-scope.md) records the outstanding Google Tasks evaluation and academic decisions for Slack, CRM, Jira and external meeting services.
- Passed 61 backend tests, 36 desktop/mobile browser tests, 11 focused backend tests and four final focused browser tests on disposable localhost infrastructure. Ruff, ESLint, TypeScript, the production build and migration schema parity passed.
- Created the [Microsoft Graph setup and verification guide](microsoft-graph.md). At the project owner’s direction, defer live Microsoft authorization and provider testing until after the rest of the project is complete. Account linking with Microsoft Entra is currently blocked. The implementation and simulated results are retained. Phase 9H requires explicit approval.

## 2026-12-13 — Phase 9H system verification

- Linked Assistant voice and text prompts to explicitly selected mock or connected email and calendar tools. Connected Assistant reads record results without copying provider records into chat. Sensitive commands create the existing live approval proposals.
- Added connected inputs or approved delivery to the four n8n workflows. Capability versions and connection IDs protect queued work and cached output. Follow-ups require a live or mock approval according to the run’s source. Calendar reminders use deduplicated in-app delivery.
- Confirmed local application and API readiness, PostgreSQL revision `20261212_0014`, and recurring ticks for all four schedules. Verified real Ollama Qwen3 4B planning, replay deduplication, and a generated email draft that stayed pending approval. The three real inference calls reported 458 input and 92 output tokens.
- Passed all 64 backend tests and 11 final focused backend tests. The first full browser run passed 34 of 36. Two Outlook cases needed an approval selector scoped to the Outlook reply. Both passed in the focused rerun, which passed all four connected-provider cases. The fresh full browser rerun passed all 36 desktop/mobile tests. The final connected workflow and audit smoke passed.
- The owner requested that live Google data verification be skipped for now. The Microsoft live deferral remains in effect. This phase used no paid API calls. Phase 10 awaits approval. See [verification](testing.md).

## 2026-12-13 — Phase 10 final testing and demonstration

- Updated 42 requirement statuses, leaving the submitted PDFs intact. Recorded the owner’s deferral of live Google and Microsoft data verification.
- Added Windows startup, health and stop scripts, prepared the synthetic executive workspace and rehearsed seven groups of checks. Published experiment cases, CSVs, a chart and reproducible tools.
- Added bounded assistant routes, speech normalization, instruction filtering for meeting summaries, concurrent workflow refresh and theme persistence. The dependency-patched regression run caught a trailing-date change that affected an unnamed commitment. Date recognition now requires a named commitment unless the due date is labelled or otherwise explicit.
- Upgraded the PDF parser and settings library, then rescanned the 94 Python pins and npm production dependencies. The checks reported zero advisories within that scope.
- The final run passed 65 backend and 38 desktop/mobile tests, production build, lint and schema parity. The local PostgreSQL database remains at head `20261212_0014`. All four n8n tick types were observed. A genuine local Ollama request generated a pending mock email draft after restart. API spending was US$0.
- The localhost demonstration is ready for acceptance. External data proof, a human timing study and independent meeting annotations remain open. [Final acceptance record](final-acceptance-report.md)
