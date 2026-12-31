# Proposed database design

## Phase 10 final database state

No phase-10 schema change was required. PostgreSQL runtime and Alembic remain at `20261212_0014`. Disposable evaluations use uniquely generated PostgreSQL databases and Qdrant collections. The Windows launcher applies normal migrations without resetting data. The prepared synthetic demonstration workspace persists across application restarts.

## Phase 9H reuse of integration records

Phase 9H requires no schema migration. `workflow_runs.data` stores the selected provider, capability versions and scoped connection IDs. The deduplication key incorporates the provider and connection scope. `workflow_runs.result` stores bounded provider-derived metadata and the existing live approval identifier for a submitted follow-up. Mock approvals retain the existing `approval_id` foreign key.

The live ledger still binds approvals to the exact payload, connection and grant versions. Workflow follow-up approvals also carry the workflow capabilities in their grant snapshot. Provider operations link to the workflow audit identifier. External credentials remain encrypted in `provider_connections`. The running Project 2 database was observed at revision `20261212_0014` on port `55432`.

Reviewed against report §4.4 and Fig. 4.6 (printed p. 33, viewer p. 41). The schema plan carries all 16 report entities into PostgreSQL and adds support records for the brief and operational flows. PostgreSQL is authoritative for structured records, ownership and lifecycle. Qdrant holds rebuildable vectors.

| Area | Tables and relationships |
|---|---|
| Identity | User, Workspace, WorkspaceMembership and AccessPolicy. Membership joins user and workspace with an Executive or Administrator role. Workspace owns policies. Session stores revocable session metadata and a token hash. Provider identities bind verified issuer/subject to User. Local test credentials are available only in enabled mock configuration. |
| Conversation | Conversation belongs to a workspace and user. Message belongs to a conversation with a unique sequence number. |
| Integrations and mail | ServiceIntegration belongs to workspace and user, unique by provider/account. Email belongs to a user and integration, unique by provider message ID within that account. Preserve source email linkage for thread/reply provenance. EmailDraft can link to a thread or email and records owner and version. |
| Calendar and meetings | CalendarEvent links integration/remote ID and optional Meeting. Meeting owns MeetingAttendee, MeetingTranscript and MeetingSummary. Transcript and summary retain provenance and version. Meeting stores visibility and explicit recording consent metadata. |
| Tasks and reminders | ActionItem links to its evidence in a meeting summary or transcript. ActionItem can link to one resulting Task, with a unique nullable task reference to preserve the figure's one-to-one relation after review. Task may have many Reminders. Reminder can also be user-owned for general reminders, subject to the agreed target and deletion policies. |
| Knowledge | Document stores source type, owner, lifecycle and version. KnowledgeChunk belongs to document and stores ordinal, reference, source range and vector ID. IndexJob queues work in the same transaction as metadata changes. |
| Review and workflow | ApprovalRequest records initiator, current version, target, canonical payload hash and decision. ActionExecution uniquely claims an approved version and records attempt/result. WorkflowExecution and WorkflowStep persist trigger, attempts, status and checkpoints. Notification holds per-user delivery state. |
| Audit | AuditLog records workspace, actor, operation, target, timestamp, outcome and correlation ID. Use append-only application operations and redacted metadata. |

Additions beyond the prompt's core list support workspace membership, session revocation, provider drafts, event identity, reviewed side-effect execution, replayable workflow steps and index synchronization. Implement these incrementally after diagram reconciliation.

Use UUID identifiers, timezone-aware timestamps, foreign keys, scoped unique constraints and indexes on workspace, owner, status and date where queried. Enforce cross-workspace relationship integrity with scoped keys or equivalent database constraints where feasible. Use Alembic revisions and deterministic seed fixtures. Use object visibility and retention rules to govern deletion and file storage. Retention and restore policies are recorded in decisions.md as open inputs.

## ER relationship mapping

| Figure 4.6 relationship | Implementation treatment |
|---|---|
| User → Conversation, Email, ServiceIntegration, Meeting, Document and Task | One user can own many records of each type. Use workspace-scoped owner keys. Conversation → Message is one-to-many. |
| User → AccessPolicy, AuditLog and Reminder | Preserve ownership or attribution. Model policy authorship separately from subjects and enforce workspace scope. Support system/workflow audit actors explicitly. |
| ServiceIntegration → Email and Meeting | One integration can provide many mail records and calendar-linked meetings. Preserve provider IDs and model CalendarEvent as a distinct provider record so independent local meetings work. |
| Meeting → MeetingAttendee and MeetingTranscript | One-to-many. Store participant attributes and allow transcript revisions/imports. |
| MeetingTranscript → MeetingSummary → ActionItem | One-to-many at each step. Preserve the source transcript key on each summary even when a meeting ID is also useful for queries. |
| ActionItem ↔ Task and Task → Reminder | Figure marks the tracked-as link as one-to-one and task reminders as one-to-many. Before review a candidate action has no task link. Keep assignee and due date nullable when the source is silent. |
| Document → KnowledgeChunk | One-to-many with stable chunk identity and vector reference. Preserve document name/type and source reference. |

Figure 4.6 uses a user password hash alongside the report's SSO flow. A hash may be retained for enabled local demo login. Live sign-in uses the linked provider identity. The figure does not specify referential delete behavior or full optionality. Document those constraints with each migration, including standalone reminders, workspace policies and the local meeting/provider split. Phase 0 only documents the design.

## Phase 2 migration

Revision `20261211_0002` adds local users, workspace memberships, expiring login sessions, and audit events. The workspace gains a checked default meeting visibility. User emails are stored normalized and unique. Memberships use a composite workspace/user key with checked roles. The session's composite foreign key references that membership and cascades when membership disappears. The browser token is represented in the database by a SHA-256 digest. Session expiration and scoped audit queries have indexes. The access-policy field is a workspace default for the later meeting module. Phase 2 provisions accounts through the operator CLI.

Phase 9E revision `20261212_0014` adds `llm_usage`. The ledger reserves capacity before every model request under a provider lock and records actual token counts when returned. Requests with uncertain usage keep their reservation for the day. The existing append-only audit trail records model attempts and results, linked to the ledger ID. Neither table stores model messages, credentials, or private reasoning.

Phase 9D revision `20261212_0013` adds structured actor, category, outcome, application, mode, reference IDs, correlation and allowlisted error-code columns to `audit_events`. Existing rows retain their identifiers and timestamps. Read-time classification handles historical records where structured metadata was unavailable. The database rejects direct update, delete and truncate operations on audit records. Existing foreign-key actions continue to govern user and workspace lifecycle operations. No application route edits audit history or applies automatic retention.

Phase 9A revision `20261212_0009` adds nullable `workspaces.owner_id` referencing the account that owns a personal workspace. Membership role governs privileged workspace operations. The registration transaction creates the account, personal workspace, Executive membership, audit entries and session together. `users.setup_pending` defaults to false for existing accounts and is set for self-registered accounts. Password changes increment `users.credential_version`. Sessions stamp the current version and reject mismatches. Both version columns default to zero so existing valid sessions remain usable after migration. The new ownership field stays null for older workspaces until an explicitly scoped ownership change is supported.

Revision `20261212_0010` adds nullable `users.email_verified_at` and `account_links` for localhost test email. The link key is the user and purpose. Each current link stores a unique token digest, credential version, issue/expiry timestamps and a consumption timestamp. Resetting a password consumes the link and increments the credential version in the same transaction. Existing accounts start unverified.

Revision `20261212_0011` adds account onboarding step and completion time. Earlier provisioned users keep their existing dashboard access. Provider grants gain an application key and uniqueness across workspace, owner, provider and application. Existing grants keep their IDs and receive the `bundle` key. OAuth attempt records carry the application and a fixed setup return flag.

Revision `20261212_0012` adds workspace capability grants with versions and review requests with one pending request per workspace and capability. Existing action ledgers store the reviewed capability versions, and live superseding links keep edited requests separate. Local approval failures and expiry carry explicit resolution fields. Old pending business proposals lack a captured grant version and require fresh review before execution. Existing executed records and provider grants are retained. Application preferences use a composite membership foreign key and persist mock selection, last error, disconnect time and last successful sync tied to the specific grant ID.

## Phase 3 migration

Revision `20261211_0003` adds conversations, conversation messages, and action approvals. Conversations carry workspace and owner keys. A composite unique key orders messages within each conversation, and another identifies retries of the user turn. FastAPI serializes writers through the conversation row.

Approval rows store the action, exact proposed visibility, status, and execution receipt. Each edit creates a new row linked to the version it replaces. Check constraints couple statuses to decision timestamps and execution receipts. The same PostgreSQL transaction locks the approval, updates workspace policy, records the audit event and commits the result. A duplicate decision reads the stored result.

## Phase 4 migration

Revision `20261211_0004` adds mock messages, calendar events, tasks, reminders and per-account sample-data markers. Approval rows gain explicit workspace and owner keys plus typed JSON payloads. The migration backfills both ownership keys and the exact previously reviewed meeting visibility from Phase 3 conversations. Dedicated productivity screens and assistant threads share approval execution.

Messages use a provider thread ID. A task can reference a scoped message, and a reminder can reference a scoped task. Calendar and task records carry integer revisions. Calendar events store UTC times and attendee lists. Cancelling an event keeps its record for audit context. Task removal checks its revision and current linked reminder count before the transactional delete.

## Phase 6 migration

Revision `20261211_0005` adds `meetings`, `meeting_sources` and `meeting_actions`. Meeting metadata includes workspace and owner keys, visibility, attendees, recurring series and revision. Each immutable source ID records kind, digest, consent attestation by the uploader, durable processing state, and extracted source lines with optional audio timings. The source serves as the version and provenance key for its summary and actions. Identical files are unique per meeting. Review persists the approved payload with nullable links to the resulting task and reminder, so a reviewed item retains its decision after a linked task is removed.

## Phase 7 migration

Revision `20261211_0006` adds `knowledge_documents`, `knowledge_chunks`, and nullable `conversation_messages.knowledge_refs`. The document retains scope, original upload bytes or an internal origin identifier, a content digest when applicable, lifecycle state and the current revision. Each chunk retains its text, source locator and deterministic per-version vector ID. Conversation references contain IDs and offsets. A prior citation becomes unavailable when its indexed revision is replaced, the document is removed, or access to the internal source changes.

## Phase 8 migration

Revision `20261211_0007` adds minute-scoped `workflow_ticks`, scoped and deduplicated `workflow_runs`, durable `workflow_steps`, and `workflow_notifications`. A run can link to one initial follow-up email approval. The security-definer tick function accepts a fixed allowlist and leaves its connection role without table permissions. PostgreSQL row locks select unclaimed work, and checkpoint/effect transactions make retries repeat-safe.

## Phase 9 migration

Revision `20261212_0008` adds transient OAuth attempts, verified Google sign-in links, scoped encrypted provider connections and immutable live approval payloads. Browser state and session bindings are stored as digests. The live approval fingerprint binds the operation to the connected account and preserves the outcome across retries.
