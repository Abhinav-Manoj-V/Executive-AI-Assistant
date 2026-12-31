# Planned API surface

Phase 1 implements health and readiness. The remaining paths are proposed. FastAPI publishes the implemented contract at `/openapi.json` and an interactive reference at `/docs`.

| Area | Planned resource or action | First phase |
|---|---|---|
| Health | GET /health/live and GET /health/ready | 1 |
| Sessions and settings | /api/v1/auth, /api/v1/me and workspace settings | 2 |
| Guide/administrator | Workspace access/confidentiality policy and scoped audit report | 2 |
| Overview | GET /api/v1/dashboard | 2 |
| Conversations and approvals | /api/v1/conversations, conversation messages, /api/v1/approvals and decision/version actions | 3 |
| Productivity | /api/v1/emails, drafts, /api/v1/calendar, tasks and reminders | 4 |
| Voice | POST /api/v1/transcriptions for validated audio | 5 |
| Meetings | /api/v1/meetings, uploads, summaries and action-item review | 6 |
| Knowledge | /api/v1/documents, re-index and search | 7 |
| Operations | /api/v1/briefings, workflows, notifications, and authenticated internal n8n triggers | 8 |
| Integration management | /api/v1/integrations, provider OAuth callbacks and disconnect. Live user SSO callback is a separate authentication endpoint. | 9 |

Use server-derived workspace authorization, allowlisted target providers, bounded JSON or multipart payloads, predictable validation errors and correlation IDs. For external writes, return proposal or execution status backed by persisted state. Define tested examples and status codes with each route.

### Phase 1 health contract

- `GET /health/live` returns HTTP 200 and `{"status":"alive"}` when the backend responds.
- `GET /health/ready` returns HTTP 200 with overall status `ready` or HTTP 503 with `degraded`. The `checks` object contains `postgres`, `qdrant` and `n8n` statuses, each `ready` or `unavailable`. PostgreSQL readiness includes verifying the installed Alembic revision. Dependency errors and secrets stay out of the response.
- The localhost Next.js status page requests readiness on the server. Cross-origin browser requests are unnecessary for this release.

## Phase 2 local identity API

| Route | Behavior |
|---|---|
| POST `/api/v1/auth/login` | Validate email and password and set the HttpOnly session cookie on HTTP 204. |
| POST `/api/v1/auth/logout` | Revoke the current session and clear its cookie on HTTP 204. |
| GET `/api/v1/assistant/usage` | Return UTC-day model request counts and reported input/output tokens per provider for the authenticated user in the active workspace. Requests without reported usage are counted separately. |
| GET `/api/v1/audit` | Return the scoped timeline, today's activity counts, pending approvals, and daily assistant/automation summary. Accepts `period`, `start`, `end`, `application`, `category`, `status`, `actor`, and `page`. Custom dates are inclusive in the account time zone. |
| GET `/api/v1/audit/{id}` | Return the authorized activity. Out-of-scope records return 404. |
| GET `/api/v1/audit/export/{format}` | Export a filtered CSV (`csv`) or printable HTML (`print`) report. Export is capped at 10,000 records per request. |
| GET `/api/v1/dashboard` | Return the user, active membership, available memberships, active workspace member count, meeting visibility and role-filtered recent audit events. |
| POST `/api/v1/workspaces/switch` | Accept `workspace_id` and update the active session membership only when the caller can access that workspace. |
| POST `/api/v1/me/settings` | Validate and save the user's `timezone`. |
| POST `/api/v1/workspace/policy` | Save `meeting_visibility` as `private` or `workspace` for an administrator's active workspace. |

The browser sends writes through the allowlisted Next.js identity route. FastAPI checks the exact configured Origin and resolves the current database membership on each authenticated request. Invalid authentication returns 401, unauthorized membership or role returns 403, malformed input returns 422 with a generic message, and database connection loss returns 503. Workspace responses are served without caching.

## Phase 9A account API

| Route | Behavior |
|---|---|
| POST `/api/v1/auth/register` | Accept `full_name`, `email`, `password`, and `password_confirmation`. Atomically create the account, an owned personal workspace, Executive membership, audit events and a session. Returns 201 with `/setup` as the destination. A duplicate returns 409 and invalid input returns 422. |
| POST `/api/v1/me/profile` | Update the signed-in user's `full_name` on HTTP 204. The application email is read-only in this phase. |
| POST `/api/v1/me/password` | Accept `current_password`, `password` and `password_confirmation`. Rotate the current session and revoke all other sessions on HTTP 204. An incorrect current password returns 403. Repeated failures are throttled. |
| GET `/api/v1/dashboard` | Adds user fields `setup_pending` and `has_password`, and the workspace field `is_owner`. Ownership and membership role are independent. |
| POST `/api/v1/integrations/google/start` | The additional `signup` purpose requests Google identity and profile. The callback binds a new application account to the Google subject. Existing accounts require their original sign-in or explicit linking from Integrations. |

The login and logout contracts remain HTTP 204. The frontend sends established users to the dashboard and pending users to the setup screen after successful sign-in. Existing operator-provisioned users default to the dashboard.

### Local email verification and recovery

| Route | Behavior |
|---|---|
| POST `/api/v1/me/email-verification/request` | Queue a verification email for the signed-in local password account when local test mail is enabled. |
| POST `/api/v1/me/email-verification/confirm` | Confirm the verification token while signed in to the same account. Returns 204 on success. |
| POST `/api/v1/auth/password-reset/request` | Accept an email and return the same 202 response for any well-formed request. Mail is issued only to an eligible verified local test account. |
| POST `/api/v1/auth/password-reset/confirm` | Accept the token, new password and confirmation. Returns 204 on success. All old sessions become invalid and sign-in is required. |

POSTs require the configured frontend Origin. Tokens expire after 30 minutes for verification and 15 minutes for resets. Invalid, expired or consumed links return 400. Passwords use the existing Phase 9A policy.

## Phase 9B onboarding and connected applications

| Route | Behavior |
|---|---|
| POST `/api/v1/onboarding/step` | Move to an adjacent onboarding step. Finishing from permission review records account completion and an audit event. |
| GET `/api/v1/applications` | Return the active workspace and per-application status, granted scopes, connected address, expiry, errors and successful read time. Secrets stay on the server. |
| POST `/api/v1/applications/{key}/mock` | Enable the scoped test selection for an available mock application. This creates no OAuth grant. |
| POST `/api/v1/applications/{key}/connect` | Start or renew an application-specific browser-bound OAuth attempt. The provider callback is the existing Google or Microsoft localhost callback. |
| POST `/api/v1/applications/{key}/disconnect` | Clear a mock selection or remove the scoped grant. Removing a legacy shared grant requires explicit shared confirmation. |

Application writes require the active `workspace_id` in the body and the configured Origin. They return 409 if the active workspace changed. The dashboard adds `user.onboarding_step`. Existing live inbox, calendar, and approval routes use application grants with fallback to legacy bundles.

## Phase 9C permissions and action review

| Route | Behavior |
|---|---|
| GET `/api/v1/permissions` | List capability purposes, target applications, current state, grant/revocation times and scoped requests. |
| POST `/api/v1/permissions/{key}` | Grant, deny or revoke. The current workspace owner must authenticate. Optional request and workspace IDs bind the decision. |
| GET `/api/v1/approval-centre` | Read a scoped view of permission requests and both existing action approval ledgers, including receipts. |
| POST `/api/v1/integrations/approvals/{id}/edit` | Create a fresh typed live version with a new request ID while retaining the original operation, event revision and account. |
| POST `/api/v1/meetings/{id}` | Propose a versioned meeting edit and return HTTP 202. |
| POST `/api/v1/documents/{id}/share` or `/delete` | Propose a versioned share or deletion and return HTTP 202. |

Use the existing local or live decision route. Writes require the configured Origin and the exact pending version. Approval records expire after 24 hours. Stale grant versions and missing provider scopes prevent execution. A 403 on an interactive capability check queues a deduplicated permission request where applicable. Commands from Assistant can return that denial as a saved reply.

## Phase 3 assistant API

All routes below use the `/api/v1/assistant` prefix. Conversations belong to their creator in the active workspace. The browser calls an allowlisted Next.js proxy. Writes require the same Origin and session checks as identity writes.

| Route | Result |
|---|---|
| `GET /conversations` | List the caller's conversation titles and update times in the active workspace. |
| `POST /conversations` | Create an empty conversation and return HTTP 201. |
| `GET /conversations/{conversation_id}` | Return the ordered transcript and its approval records. |
| `POST /conversations/{conversation_id}/messages` | Accept `content` and a client-generated UUID `request_id`. Persist the user message and graph result together. Retrying the same text with the same ID reuses the stored turn. |
| `POST /conversations/{conversation_id}/approvals/{approval_id}/edit` | Accept `meeting_visibility` of `private` or `workspace`. Supersede the previous proposal and return the replacement. |
| `POST /conversations/{conversation_id}/approvals/{approval_id}/decision` | Accept `decision` of `approve` or `reject`. Approval executes the exact stored value after checking the current administrator role. Repeating an identical decision returns the stored outcome. |

Objects unavailable to the active workspace and account return 404. A decision that conflicts with the persisted version returns 409. Invalid or additional input fields return 422.

## Phase 4 productivity API

The browser reaches these endpoints through the allowlisted productivity proxy. The active workspace and signed-in account determine resource ownership.

| Method and path relative to `/api/v1/productivity` | Purpose |
|---|---|
| `POST /demo` | Load synthetic records once per account and workspace. |
| `GET /mail`, `GET /mail/{id}` | List/search mock Inbox or Sent and retrieve a message, its excerpt summary and thread. |
| `GET /events`, `GET /availability` | List events in a local date window and check a proposed interval for conflicts and nearby free slots. |
| `GET /tasks`, `POST /tasks`, `POST /tasks/{id}` | List, create and edit local tasks. Updates require the latest revision. |
| `GET /reminders`, `POST /reminders`, `POST /reminders/{id}` | List, schedule, edit, dismiss or reopen reminders. A reminder can link to one owned task. |
| `GET /approvals`, `POST /approvals` | List personal approvals and propose an exact typed action. |
| `POST /approvals/{id}/edit`, `POST /approvals/{id}/decision` | Replace a version and approve or reject a specific version. |
| `GET /status` | Return important mail count, today’s events, pending/overdue tasks and due reminders. |

The action discriminant selects one of `set_meeting_visibility`, `send_email`, `create_event`, `update_event`, `cancel_event`, and `delete_task`. Updated or cancelled events and deleted tasks carry the reviewed resource revision. Repeated decisions return the stored result. Mutations use the same session and Origin checks as earlier phases.

## Phase 5 voice API

Both endpoints use the active workspace session and require the configured frontend origin. Responses use `Cache-Control: no-store`.

| Method and path | Contract |
|---|---|
| `POST /api/v1/voice/transcriptions` | Raw `audio/webm`, `audio/ogg`, `audio/mp4`, or `audio/wav` bytes. Limit 8 MiB and 30 seconds of decoded audio. Returns `text`, `language`, and `duration_seconds` in JSON. Audio and transcript drafts stay in memory. |
| `POST /api/v1/voice/replies/{conversation_id}/{message_id}` | Renders a saved assistant answer, clarification or proposal in an owned conversation. On Windows the response is mono PCM `audio/wav`. |

Voice requests can return 413 for an oversized recording, 415 for an unsupported content type, 422 for invalid or empty audio, 429 when the local engine is busy, and 503 when the required local model or speech engine is unavailable. A nonexistent or out-of-scope reply returns 404.

## Phase 6 meeting API

Authenticated reads are scoped to the active workspace. Private meetings are visible only to their owners. Workspace-visible meetings are readable by members. Mutations require the same frontend origin and the meeting owner.

| Endpoint | Contract |
|---|---|
| `GET /api/v1/meetings?q=...` | Recent records, optionally filtered by title or recurring series. An optional timezone-aware `before` parameter filters by meeting date. |
| `POST /api/v1/meetings` | Create a meeting with `title`, timezone-aware `held_at`, optional `series`, `attendees` and `visibility`. Omitted visibility uses the workspace default. |
| `GET /api/v1/meetings/{id}` | Returns ordered sources, processing state, source-line evidence, summary, decisions and reviewed actions. Task identifiers and task status are visible to the meeting owner. |
| `POST /api/v1/meetings/{id}` | Update metadata with the current `revision`. Stale revisions return 409. |
| `POST /api/v1/meetings/{id}/sources?kind=...&consent=true` | Raw UTF-8 `text/plain` for notes and transcripts, or raw audio with consent. Returns 202 and a source ID. Repeating identical bytes returns the existing source. |
| `POST /api/v1/meetings/{id}/sources/{source}/retry` | Requeue a failed source after addressing the failure. |
| `POST /api/v1/meetings/{id}/actions/{action}` | Explicitly reject or approve the extracted action. Approval includes the reviewed `title` and optional timezone-aware `due_at` and `remind_at`. Identical replays return the same conversion, and changed decisions return 409. |

## Phase 7 Knowledge API

Knowledge routes use the active authenticated workspace. POST requests require the configured frontend origin. Document management and changes apply to the document owner.

| Endpoint | Contract |
|---|---|
| `GET /api/v1/documents` | List your indexed, pending and failed source copies and their revisions. |
| `GET /api/v1/documents/sources` | List authorized internal source options and their sharing eligibility. |
| `POST /api/v1/documents/upload?kind=...&name=...&visibility=...` | Raw bounded PDF, TXT or DOCX upload. Returns 202 with a queued document. Byte-identical repeated uploads with the same format and visibility return the existing record. |
| `POST /api/v1/documents/import` | Queue an authorized internal source by `kind`, `source_id` and optional `visibility`. |
| `POST /api/v1/documents/search` | Accepts `question` and returns a grounded response with exact excerpts and citation IDs, or an explicit no-evidence response. |
| `GET /api/v1/documents/{id}/chunks/{chunk}` | Return contextual source text and its locator after checking the current document version and scope. |
| `POST /api/v1/documents/{id}/reindex` | Queue a rebuild for the supplied `revision`. Imported sources are checked and read again. |
| `POST /api/v1/documents/{id}/delete` | Invalidate retrieval immediately and queue index cleanup for the supplied `revision`. Repeating removal is safe. |

## Phase 8 workflows

All browser routes below are scoped to the signed-in account and active workspace. Mutations require the configured browser origin.

| Endpoint | Behavior |
|---|---|
| `GET /api/v1/workflows` | List scoped runs and states. Optional `kind` filters the history. |
| `GET /api/v1/workflows/options` | List owned calendar events and meeting sources eligible for a manual run. |
| `POST /api/v1/workflows/run` | Queue `daily`, `prep`, `post` or `reminders`. Preparation and follow-up require the target ID. Returns the existing run on an identical request. |
| `GET /api/v1/workflows/{id}` | Read checkpoints, results and authorized evidence. |
| `POST /api/v1/workflows/{id}/retry` | Requeue a failure or wake a waiting run without clearing committed checkpoints. |
| `POST /api/v1/workflows/{id}/draft-approval` | Submit the exact draft and recipient to the existing mock email approval gate. Sending remains a separate approval decision. |
| `GET /api/v1/workflows/overview` | Latest briefing, accessible recent meeting and unread count. |
| `GET /api/v1/workflows/notifications` and `POST /api/v1/workflows/notifications/{id}/read` | List personal alerts and mark one read. |

n8n invokes the authenticated PostgreSQL function `public.enqueue_workflow_tick(text)` using a dedicated login on the local Compose network. It accepts only the four known workflow kinds, uses database time and returns whether it inserted a tick in the current minute.

## Phase 9F Google Workspace

| Endpoint | Behavior |
|---|---|
| GET `/api/v1/integrations/google/records/inbox?q=` | Retrieve recent inbox results or search Gmail with a provider query. |
| GET `/api/v1/integrations/google/gmail/threads/{id}` | Open a scoped Gmail thread as plain text. |
| POST `/api/v1/integrations/google/gmail/threads/{id}/draft/{message}` | Prepare an editable local reply with pinned thread and message references. Submit through the existing live proposal endpoint. |
| GET `/api/v1/integrations/google/calendar/availability` | Check a timezone-aware range on the connected primary calendar. Returns busy intervals without titles. Google event creation and modification recheck occupancy before dispatch. |
| GET `/api/v1/integrations/google/drive/files` | Find files with optional name query and provider page cursor. |
| GET `/api/v1/integrations/google/drive/files/{id}/download` | Download a supported authorized file, or export a native document as PDF. |
| POST `/api/v1/applications/{key}/revoke` | Revoke Google consent for the account and remove matching local grant records in the active workspace. Requires the configured Origin and the active workspace ID. |

## Phase 9G Microsoft Graph

The Outlook and Microsoft Calendar cards own separate grants. Graph routes use the authenticated user and workspace, verify backend capability grants, and check the application’s current provider scopes after any token refresh. Calendar writes and mail delivery still use exact, individually approved versions and scoped receipts.

| Endpoint | Behavior |
|---|---|
| GET `/api/v1/integrations/microsoft/records/inbox?q=` | Read recent inbox messages or run a Microsoft Graph message search. |
| GET `/api/v1/integrations/microsoft/outlook/thread?key=` | Return up to 25 messages in the signed-in mailbox conversation as plain text or previews. |
| POST `/api/v1/integrations/microsoft/outlook/thread/draft?key=&message=` | Generate a local reply draft with the original conversation, message and single recipient pinned for review. |
| GET `/api/v1/integrations/microsoft/records/calendar` | List upcoming events from the primary calendar. |
| GET `/api/v1/integrations/microsoft/calendar/availability` | Check a timezone-aware interval for conflicts in the primary calendar. Returns only occupied time ranges. |
| POST `/api/v1/integrations/microsoft/propose` | Review an exact mail, reply, event creation, event modification or cancellation. Reply dispatch validates the provider’s current routing. Calendar creation and modification recheck conflicts. |

Microsoft email receipts record Graph acceptance. Delivery can be confirmed in the demonstration mailbox. See [Microsoft Graph on localhost](microsoft-graph.md).

## Phase 10 assistant behavior

The existing conversation message endpoint accepts the selected email/calendar source. A recognized natural-language briefing command queues the daily brief. Preparation queues the next eligible meeting through the existing scoped workflow service. Dictated “in box” and spoken hour formats normalize to the same validated tools. An explicit-recipient email request creates a draft proposal and uses the approval endpoint for a decision. Proposal and decision contracts and HTTP routes retain compatibility.

## Phase 9 integration API

`GET /api/v1/integrations/capabilities` reports enabled modes. Signed-in users can list connections, read their provider inbox/calendar, create a live proposal and make a version-bound decision under the active workspace. Disconnect and unlink use authenticated same-origin requests.

`POST /api/v1/integrations/{provider}/start` starts a PKCE flow. The browser receives the authorize URL and a transient HTTP-only cookie. The two frontend callback URLs forward the returned code and state to FastAPI for single-use redemption. Google sign-in is restricted to already linked local accounts. Live proposals and approvals are available under the integrations API separately from mock productivity. Tokens are never included in these responses.
