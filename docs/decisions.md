# Decision register

## Proposed

| Decision | Rationale and next verification |
|---|---|
| Local mock-first modular monolith | Typed adapters give the same UI/business logic for mock and live providers. Verify the no-credentials startup and provider failure behavior. |
| Keep LangGraph and n8n with distinct roles | LangGraph handles model reasoning and tool choice. n8n triggers scheduled operational jobs while FastAPI owns state and approvals. |
| Keep PostgreSQL authoritative and Qdrant rebuildable | Authorization and lifecycle remain consistent across database and vector index operations. |
| Store exact approval versions and execution state | Enforces review in backend code and handles edits, concurrent approval and uncertain provider results. |
| Use CPU-first speech and embeddings | Start with small models based on this host and measure usability. Benchmark the optional local LLM after the baseline flows work. |
| Plan a Node 24 LTS and Python 3.12 runtime baseline | Test the targeted stable versions and Windows wheels before pinning. Current native Node/Python installations stay available. |
| Use the supplied folder as the repository root | Preserve the supplied root-level sources and put editable planning documents under docs. |
| Retain the budget's support stack | Add Valkey/Celery as needed for asynchronous jobs starting with meetings/indexing, while n8n retains schedules and workflows. Mailpit is used in the local verification profile. Use LangChain for the relevant RAG primitives, local storage for artifacts and FFmpeg when an audio format requires it. PostgreSQL holds durable job state. |

## Team input and approval

| When | Item | Proposed resolution |
|---|---|---|
| At Phase 0 close | Foundation go-ahead | Approve the reviewed localhost and mock-first baseline, phase plan and support-service staging. Phase 1 contains foundation work only. |
| Before foundation schema choices | Account and actor model | Approve external OIDC SSO for live sign-in plus an explicitly enabled local mock account path, preserving the report's SSO requirement and ER credential field where applicable. The guide/administrator configures policy and reviews scoped audit records. |
| Before affected module | Auth and privacy | Confirm demo account provisioning, workspace membership, administrator audit scope, meeting consent and visibility, source retention/deletion, audio limits, and any institutional policy. Proposed default is explicit enrollment and private meeting access. |
| Before affected module | Time and language | Confirm default user timezone, supported meeting languages, transcription quality targets, offline behavior and schedule restart policy. Use timezone-aware data and surface ambiguity. |
| Before Phase 9E | Connector priority and access | Prioritize Google identity, Gmail and Calendar, then scoped Drive and Google Tasks under the budget strategy. Microsoft Graph is an explicit academic target subject to tenant permissions. Confirm Slack, CRM, Jira and meeting-service artifact priorities with the guide based on the figures, available demo accounts and API permissions. |
| Before paid API use | Provider and spending cap | Evaluate mock/local providers first. If a paid provider is necessary, obtain explicit approval for provider, budget and authorized data handling. |

The report's feasibility chapter discusses possible cloud costs. The finalized strategy chooses localhost for the S8 application, with internet access for approved provider calls. The report's meeting use case is met first with permitted recordings and uploaded artifacts. Automated remote capture is deferred by the budget. The report depicts potential external platforms more broadly than the budget's demo profile. Record each connector's outcome and escalate material scope changes before implementation. Diagram ambiguities and design responses are recorded in [academic review](academic-review.md).

## Phase 1 implementation notes

- The initial workspace revision creates only the workspace table. Membership and session tables belong to Phase 2.
- The browser opens Next.js on loopback. Next.js reads FastAPI readiness on the server. FastAPI verifies the database's migration revision and probes Qdrant and n8n. n8n retains its own local editor state in a separate named volume.
- Validation used Python 3.12.16 and Node 26.14.0, with Node 24 LTS as the team baseline. The lock files pin exact frontend and backend dependencies. ESLint 9 is pinned for compatibility with the Next.js configuration's current React, import and accessibility lint plugins.

## Phase 2 implementation notes

- The operator provisions local accounts and workspace membership. Local passwords are salted with scrypt, failed attempts are throttled per account, and timed sessions store token hashes. The HttpOnly, host-only, SameSite=Lax cookie is configured for the HTTP loopback demo. Live identity and deployment settings are covered by later integration phases. [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
- The frontend passes the browser's original Origin to FastAPI for state changes. FastAPI compares it with the explicitly configured loopback origin and checks membership and role in the database. [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).
- Workspace administrators can view workspace audit activity and change meeting privacy. Earlier desktop health moved to `/status`. The dashboard presents current workspace data, settings and role.
- Mailpit is an optional local capture profile. Operator-provisioned accounts require no email exchange. Provider sign-in remains scheduled with the live adapter work.

## Phase 3 implementation notes

- Use the deterministic mock provider behind the typed provider protocol. PostgreSQL owns conversation history and durable review state. LangGraph owns routing and one-turn execution. Hosting and paid inference are outside the local phase.
- Use workspace meeting privacy to prove a real approval-gated write with an existing administrator action. Email, calendar and task tool adapters remain in Phase 4.
- Keep approval versions immutable with respect to action parameters. Editing creates a replacement, and the previous version becomes ineligible. The backend checks the current workspace role at execution and locks the pending row before applying the update.
- Use caller-supplied message IDs for turn retries and lock local approval writes transactionally. The execution semantics apply to the local PostgreSQL tool. Future external operations will need adapter-level idempotency and reconciliation.

## Phase 4 implementation notes

- Mock inbox and calendar records are private to one account within a workspace. Operators load the sample records explicitly. Sample markers make the load repeat-safe.
- Calendar availability identifies exact overlaps and nearby free intervals. All-day dates use the account’s local midnight and an exclusive end. Approvals recheck availability before writing and respect event revisions.
- Task creation, editing and completion are local and immediate. Task deletion requires approval with the reviewed task revision and linked reminder count. Reminder dismissal preserves its data.
- Mail summary is a deterministic excerpt. Mock reply drafting uses the matching message’s subject and reply thread. Simulated sends stay in the localhost database.

## Phase 5 implementation notes

- Use CPU INT8 faster-whisper with the pinned multilingual Base model. Keep verified model files in the ignored local cache and load them on first transcription.
- Use a 25-second browser recording limit and explicit transcription, review, and send controls. Only the submitted message enters conversation history.
- Prefer local browser voices. Use Windows SAPI for local WAV playback when the browser has no local voice or the browser voice fails. The localhost browser used for verification exposed no local voices.

## Phase 6 implementation notes

- Workspace meeting policy supplies the default visibility for new records. Making a specific meeting private limits it to its owner, including when another member is an administrator.
- Keep original files and sourced transcripts local. Separate source versions by upload identity and digest. Independent notes, transcripts and recordings remain traceable to their own evidence.
- Use a deterministic, extractive local provider for Phase 6. Its decision patterns and action labels support repeatable demonstrations. Review is required before task creation, and a reminder needs a confirmed time. Recurring series group history by name and do not create calendar bookings.

## Phase 7 implementation notes

- Use the official Sentence Transformers all-MiniLM-L6-v2 ONNX export with masked mean pooling and normalized CPU embeddings. The pinned runtime keeps inference offline after the one-time model download.
- Use extractive evidence by default. The optional loopback Ollama adapter selects retrieved excerpts from a validated list. Neither provider triggers assistant tools from source text.
- Index explicit copies of internal sources. Retain live permission checks for email, chat, and meetings even when an index update is pending. Re-index reads the current source version. Shared uploads use an explicit workspace scope.

## Phase 8 implementation notes

- Keep FastAPI bound to loopback on the host. n8n uses a limited PostgreSQL credential for local trigger ingress inside Compose, avoiding a new host listener.
- Schedule daily briefings using each account’s time zone. Use a 90-minute window for preparation and upcoming-meeting alerts. Routine manual repeats return the same daily, event-version or meeting-source run.
- Use in-app notifications and the existing mock email approval workflow. Participant addresses are entered during draft review.

## Phase 9 implementation notes

- Google sign-in uses a verified provider subject linked by an existing local user. Local workspace membership determines roles.
- Separate live operations from the Phase 4–8 mock productivity and workflows. Require an exact review for each connected account and keep unknown external outcomes from replaying. A hosted model can propose only known local read intents.
- The earlier Phase 9 work implemented Google identity, Gmail, Google Calendar, Graph mail/calendar and the OpenAI adapter. The revised plan tracks live acceptance in Phase 9E. Additional connectors depend on account access and agreed scope.

### Phase 9A account management

- Self-registered users own a personal workspace and have its Executive role. Ownership does not convey policy-administration, audit-review, or global privileges. Earlier provisioned roles and sessions retain their behavior.
- Local accounts use syntactic email validation, unique normalized addresses, existing salted scrypt hashes, a 15–128 character password policy with basic weak-password screening, and per-account failed password throttling. Password changes require the current password and revoke other sessions. [NIST password guidance](https://pages.nist.gov/800-63-4/sp800-63b.html) · [OWASP session guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
- Google sign-up uses the verified identity response and stores its subject. An email match never automatically links an existing account. Google sign-in and profile consent are independent of productivity connectors. [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)
- Local addresses are unverified at registration. The optional Mailpit flow confirms access to an `@example.test` inbox before allowing password recovery. It runs on loopback for the trusted operator. Mailpit does not establish ownership of external mailboxes. Google-only accounts retain Google sign-in. Email address changes and external recovery remain outside the localhost flow. [Mailpit web inbox settings](https://mailpit.axllent.org/docs/configuration/http/) · [OWASP reset guidance](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html)
- Phase 9A records successes and known-account failures in scoped audit rows and denied anonymous attempts in local logs. Anonymous logs omit passwords, tokens and submitted addresses. Existing workspace administrators see only the recent workspace activity. Phase 9D covers expanded reporting and retention.

### Phase 9B onboarding and connection decisions

- Self-registered users complete welcome, optional application setup and permission review. The completion gate applies to the dashboard. Account progress survives sign-out, while connection choices belong to the current account and workspace.
- An independent OAuth grant represents each supported application. Existing provider bundles are retained for previously provisioned connections and authorized live operations. Newly scoped grants take precedence for their application. Disconnecting an application also suppresses fallback to an older shared grant for that application. Other applications can keep using the shared grant.
- Mock selections use synthetic permission and account data and never reach the live adapter. Unsupported applications are listed as unavailable. The development team maintains provider OAuth configuration and authorizes live testing in Phase 9E.
- Phase 9C separates provider OAuth consent, owner-controlled capability grants and approval of a specific version. Direct authentication to the workspace grants no assistant capability. Administrator policy authority remains independent from owner approval of private business actions.
- Decisions serialize with the capability checks that claim and dispatch live operations. A revoked and re-granted capability gets a new version. A previously claimed external call can finish before revocation takes effect, and provider uncertainty remains recorded without automatic replay. [OWASP transaction authorization](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html)

- A timestamp represents a successful provider read through the live tool. Consent itself and a mock selection do not record a synchronization. Disconnect removes local token access. Consent revocation is available in the provider's account settings.

### Phase 9G Microsoft Graph

- Use the Outlook and Microsoft Calendar cards for new delegated grants. Outlook thread replies validate the reviewed subject and the single effective provider reply recipient. A Graph acceptance receipt describes the submission, and the audit row identifies mock or real execution.
- Check the connected primary calendar for overlapping events with `calendarView`, which supports both Outlook.com and work or school mailboxes. Event changes retain the organizer and revision checks.
- Keep the academic connector references and account gates in the [connector scope matrix](connector-scope.md).

### Phase 9H connected execution

- Keep n8n confined to the existing authenticated tick function. Resolve provider connections and authorize operations in the worker and approval APIs.
- Give each manual run an explicit source. Keep the scheduled source set to mock until the operator enables an authorized provider. Provider failures remain visible and require a deliberate retry or a separate mock run.
- Persist bounded connected-workflow metadata under its workspace scope. Recheck current grants before showing the result, and resolve meeting context and citations through the existing authorized readers.
- Defer both Google data and Microsoft Graph live acceptance as directed by the project owner. Keep those limits visible in demonstration records.

### Phase 10 acceptance decisions

- Use the Windows launcher with local cached model assets and Mock for email/calendar during the approved demonstration. Keep the explicit live connector deferrals in the traceability and submission gates.
- Use deterministic typed routes for recognized commands when running the local model. The measured direct model showed unstable routing on classroom hardware and this prompt set. Model text generation and fallback planning remain local.
- Rehearse with synthetic data and publish raw benchmark evidence. Keep scripted API timings distinct from human productivity improvement. Maintain participant and independent annotation studies as open items.
- Apply the package advisory fixes without changing the system architecture or database schema.
