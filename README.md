# Executive AI Assistant

Voice-driven executive productivity system for the KTU B.Tech CSE (Data Science) S8 Main Project at St. Thomas College of Engineering and Technology, Mattannur. Developed by a four-member team.

The local Executive AI Assistant includes self-service registration, personal workspaces, persistent voice and text interaction, local Ollama or mock inference, connected applications, and executive action review. See [progress](docs/progress.md) for the current phase and approval gate.

- [Requirements and traceability](docs/requirements.md)
- [Academic diagram review](docs/academic-review.md), [architecture](docs/architecture.md) and [database design](docs/database-design.md)
- [Phase plan and team ownership](docs/development-plan.md)
- [Development environment](docs/environment.md), [budget strategy](docs/cost-estimate.md), and [decision register](docs/decisions.md)
- [Progress](docs/progress.md) and [development log](docs/development-log.md)
- [API contract plan](docs/api-documentation.md), [testing](docs/testing.md), and [demonstration](docs/demo-guide.md)

## Run the application on Windows

Use Docker Desktop in Linux containers mode, Node.js 24 LTS, Python 3.12 and Git. From the project root, check `docker version` for a **Server** section and run the setup script in PowerShell. The script creates an ignored local environment file when needed, starts PostgreSQL, Qdrant and n8n, creates the backend virtual environment, installs locked dependencies, and applies the current migrations.

```powershell
Set-Location -LiteralPath 'E:\Project 2'
.\scripts\Initialize-Local.ps1
```

The default localhost ports assume a single active stack. If Docker Desktop also shows `ceo-ai-starter`, check its port mappings with `docker ps` before starting this project. The starter may already serve the UI on `3000`, the API on `8000`, and the infrastructure ports. This checkout uses the `executive-ai-assistant` Compose project and can publish PostgreSQL on `55432` by setting `POSTGRES_PORT` and the port in `DATABASE_URL` to `55432` in its local `.env`. Each project's PostgreSQL uses a separate named volume.

Run these commands in two PowerShell terminals.

```powershell
Set-Location -LiteralPath 'E:\Project 2\backend'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
Set-Location -LiteralPath 'E:\Project 2\frontend'
npm.cmd run dev
```

Open [the workspace dashboard](http://127.0.0.1:3000). The dashboard directs visitors to local sign-in. Use [system status](http://127.0.0.1:3000/status) to check services before sign-in. [API liveness](http://127.0.0.1:8000/health/live) should return HTTP 200, and [API readiness](http://127.0.0.1:8000/health/ready) should return HTTP 200 when the migrated database, Qdrant and n8n are ready. Readiness returns HTTP 503 with individual service statuses during a dependency outage. The [local n8n editor](http://localhost:5678) has a separate local owner setup.

Run Pytest and Ruff from `backend`, and lint, typecheck and Playwright from `frontend`. See [testing](docs/testing.md) for the exact commands. Stop infrastructure with `docker compose stop` from the project root. Named volumes retain local data.

## Create or manage a local account

Open [the account page](http://127.0.0.1:3000/login) and select **Sign up**. Enter a full name, personal or work email address, and a password of at least 15 characters. The app creates a private personal workspace with you as its owner and Executive. **Workspace setup** welcomes you, lets you choose optional connections, and shows the permissions granted before you finish. You can sign out and resume on the same step. **Finish setup** opens the dashboard. In **Personal settings**, you can update your name and time zone and change your application password.

Google sign-in and sign-up are available with a configured Google Workspace or personal Google OAuth account. Gmail, Calendar, and Microsoft Graph data permissions are managed independently. Locally entered addresses receive syntax validation. The optional localhost recovery flow verifies a test inbox and delivers a one-time reset link through Mailpit. It supports only `@example.test` accounts.

To provision an operator-managed development account, workspace, or administrator, run the following after migrations. The tool prompts for a password in the terminal.

```powershell
Set-Location -LiteralPath 'E:\Project 2\backend'
.\.venv\Scripts\python.exe -m app.provision --workspace executive --workspace-name "Executive Workspace" --email admin@example.test --name "Workspace Admin" --role administrator
```

Use `--role executive` and another email address to create an executive account in the same workspace. To grant an existing account a membership in another workspace, use its email and the target workspace slug. Sign in at [127.0.0.1:3000](http://127.0.0.1:3000). When changing the frontend port or hostname, set `FRONTEND_ORIGIN` in the root environment to the exact loopback origin and restart FastAPI. A browser using `localhost` has a separate origin from `127.0.0.1`.

### Use Forgot password on localhost

1. Set `ACCOUNT_MAIL_PORT=1025` in the ignored root `.env` and restart FastAPI. Optionally set `MAILPIT_UI_AUTH` in the same file to protect the Mailpit web inbox with an operator login. Start Mailpit with `docker compose --profile verification up -d mailpit`.
2. Sign in to your `@example.test` account. In **Personal settings**, choose **Send verification link**. Open the link from [the local Mailpit inbox](http://127.0.0.1:8025) in the browser signed in to that account and confirm it.
3. From **Login**, choose **Forgot password?** and submit that address. Open the new reset link in Mailpit within 15 minutes, choose a new password, and sign in again.

Mailpit is a shared local test inbox for the trusted operator. It proves access to captured test messages. External mailbox verification and recovery are unavailable. See [testing](docs/testing.md) for the isolated verifier and [Mailpit web inbox configuration](https://mailpit.axllent.org/docs/configuration/http/) for its security settings.

## Use the assistant

After signing in, open **Assistant** in the workspace navigation or go to [the local assistant](http://127.0.0.1:3000/assistant). Start a conversation. Try `Show workspace summary`, `Set meeting privacy to workspace`, or `Set meeting privacy` followed by `private`.

A workspace administrator reviews changes to the administrative default policy. Workspace owners review private business operations in **Approval Centre**. Edits create a new version for review. The assistant uses the deterministic mock provider by default. Set `ASSISTANT_PROVIDER=disabled` to pause new turns while retaining access to saved conversations. The assistant can also use the mock email, calendar, task and reminder tools.

For local Ollama setup, optional hosted configuration, limits and monitoring, see [Assistant LLM on localhost](docs/llm.md).

## Review Audit & Activity

Open **Audit & Activity** from the workspace dashboard. Executives can review recorded assistant, approval, application, and workflow outcomes, filter the timeline using their configured time zone, and export the filtered CSV or printable report. The daily summary is computed from recorded outcomes. Administrator access is limited to account, security, and permission activity in the active workspace.

## Manage executive permissions

Open **Permissions** to grant, deny or revoke an assistant capability. Access starts denied. A blocked command creates a request with its required capability and purpose. Grant the capability, then retry the command. Provider consent remains in **Connected Applications** and does not grant internal access.

Open **Approval Centre** to review the exact parameters and recipients or resources for proposals, see outcomes and receipts, and approve, reject or edit the pending version. Capabilities do not send email, write or cancel calendar events, edit meetings, share protected records, or delete important records by themselves. Pending actions expire after 24 hours.

Workspace administrators retain security policy and workspace audit responsibilities. For a legacy workspace created before ownership was recorded, the local operator can assign a specific Executive once by provisioning that membership with `--workspace-owner`. Workspace recognition by the app does not assign business permissions. The designated owner grants them explicitly.

## Use mock productivity tools

Open **Productivity** after signing in. Select **Load sample data** to create a private sample inbox, calendar, tasks and reminder for the active workspace account. Repeating this step preserves existing records.

- **Inbox** supports search, important-message filtering, threads, local drafts and follow-up tasks. **Sent** shows approved simulated messages.
- **Calendar** offers day and seven-day views, timed or all-day events, attendee editing, conflict checks and free-slot suggestions. All-day end dates are exclusive.
- **Tasks & reminders** shows task priority, deadlines, completion, overdue items and due reminders. Dismiss a reminder to remove it from the active queue.
- **Approvals** shows the exact draft or calendar change before simulation. It also reviews task deletions and any linked reminders that will be removed.

The Assistant accepts commands such as `Show important emails`, `Draft a professional reply to the latest email about the project review`, `Schedule a project review meeting tomorrow at 10 AM`, `Create task Prepare project slides`, and `Remind me to check slides tomorrow at 9 AM`. Mock sends and bookings stay in the localhost database. Reminder delivery and meeting record links are scheduled for later phases.

## Use voice on localhost

On this checkout the Whisper Base model is already cached. On a fresh checkout, install the locked dependencies with the setup script, then run the one-time model download from the backend directory. The weights are about 146 MB and the default cache is `.local/whisper/base` at the project root. Transcription runs on the local CPU after setup.

```powershell
Set-Location -LiteralPath 'E:\Project 2\backend'
.\.venv\Scripts\python.exe -m app.download_whisper
```

1. Open **Assistant** and select a conversation. Choose **Voice input**, then **Start microphone** and allow access when prompted.
2. Speak a short command. Choose **Stop recording** and **Transcribe recording**. The recorder stops automatically after 25 seconds.
3. Edit the **Transcript** field, select **Add transcript to message**, and then choose **Send**. Saved chat contains the message you send. The recording and transcript draft are kept in memory.
4. Select **Speak reply** to listen. Playback uses an installed local browser voice or falls back to the Windows speech engine. If the browser blocks automatic playback, choose **Play local audio**.

## Process meetings on localhost

Open **Meetings** from the dashboard to create a private or workspace-visible record. Add a recurring series and attendees if helpful. Upload UTF-8 notes or a transcript, or confirm participant consent before recording or uploading audio. When processing finishes, use the source links to check the summary, decisions and follow-ups. Review an action before creating a personal task and optional reminder. Task completion appears on the original action.

Install the updated locked backend dependencies and apply migrations with `scripts/Initialize-Local.ps1`. Prepare the local Whisper model as described above. Start the broker from the project root.

```powershell
Set-Location -LiteralPath 'E:\Project 2'
docker compose --profile meetings up -d --wait valkey
```

From the backend directory, start the worker and scheduler in separate terminals. Keep both running while processing meeting sources.

```powershell
.\.venv\Scripts\python.exe -m celery -A app.meeting_worker:app worker --pool solo --loglevel INFO
```

```powershell
.\.venv\Scripts\python.exe -m celery -A app.meeting_worker:app beat --loglevel INFO --schedule '..\.local\meeting-beat'
```

For a single-process localhost run without the broker, run `.\.venv\Scripts\python.exe -m app.meeting_worker` from the backend directory. Both run modes process the PostgreSQL queue and store private bytes under `.local/meetings` by default. Audio supports WAV, WebM, Ogg, MP3 and M4A/MP4, up to 24 MiB and 20 minutes. Notes and transcripts support up to 256 KiB or 2,000 nonempty UTF-8 lines. The local extractor recognizes explicit decisions and commitments. For structured notes, use labels such as `Decision: Keep the current budget` and `Action: Send the report; owner: Riya; due: Friday`.

## Search local knowledge

Install the locked backend dependencies, apply migrations, and cache the embedding model once from the backend directory. Qdrant must be ready, and the meetings/knowledge worker and scheduler use the same startup commands listed above.

```powershell
Set-Location -LiteralPath 'E:\Project 2\backend'
.\.venv\Scripts\python.exe -m app.download_embeddings
```

Open **Knowledge** to upload a PDF with a text layer, UTF-8 TXT, or DOCX up to 8 MiB. Use **Import existing source** to index permitted mock email, meeting transcripts or summaries, and your saved conversations. Documents start private. Meeting imports can be shared only by the owner of a workspace-visible meeting. Private email and conversations remain private.

Wait for **Indexed**, ask a question and select a citation to open the corresponding page, paragraph, line range, message, or timestamped transcript segment. In Assistant, try `Search knowledge for the approved project budget`. **Re-index** refreshes imported text from its current source. **Remove** takes the indexed copy and its citations out of search without deleting an imported email, meeting, or conversation.

The default provider returns exact excerpts using the cached MiniLM model and local Qdrant. An optional local Ollama model can choose from the same authorized excerpts. Set `KNOWLEDGE_OLLAMA_MODEL` to an installed model and keep `KNOWLEDGE_OLLAMA_URL` on loopback. [MiniLM model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) · [Ollama structured outputs](https://ollama.com/blog/structured-outputs)

## Run executive workflows

Start and publish the four localhost n8n workflows using `python -m app.configure_workflow_queue --smoke` in the backend virtual environment. Continue running the meeting/knowledge Celery worker and scheduler, or use the single-process worker described above. Full setup and import instructions are in [local n8n](infrastructure/n8n/README.md).

Open **Workflows** from the dashboard to run an executive briefing, prepare for an upcoming calendar event, review a meeting follow-up, or scan reminders. The dashboard links to your latest briefing, notifications, and most recent accessible meeting. In Assistant, `Show today’s executive briefing` returns the current briefing or queues it.

An automatic follow-up waits for the meeting’s action review. Approved actions can become tasks and linked reminders. The workflow prepares a local email draft and indexes the meeting summary privately. To use mock email delivery, open the draft, supply the recipient, and review the request in **Approvals**. Reminders and due alerts appear in **Workflows → Notifications**.

## Run the integrated localhost journey

Start PostgreSQL, Qdrant, n8n and Valkey with `docker compose --profile meetings up -d --wait` from the repository root. Apply migrations in the backend virtual environment with `python -m alembic upgrade head` and start the web app and FastAPI as described above. Run `python -m app.meeting_worker` in a third backend terminal for meetings, Knowledge, and workflow queues. Install and publish the four n8n schedules if they have not already been published. [Local n8n setup](infrastructure/n8n/README.md)

Use **Assistant → Email and calendar source** to choose Mock, Google Workspace or Microsoft Graph for email and calendar commands. Connected reads use the signed-in executive’s grants. Open **Integrations** to view current provider records and **Approval Centre** to decide on the exact live action. Select **Data source** in **Workflows** for a manual run. For scheduled runs, set `WORKFLOW_PROVIDER=google` or `microsoft` in the ignored root `.env` after authorizing a dedicated account, and restart the API and worker. The default is `mock`. Hosted model calls require separate approval. [Demonstration walkthrough](docs/demo-guide.md)

## Phase 10 demonstration launcher

Use the existing initialization steps to create the virtual environment and install the locked dependencies. Then start the Project 2 demo from the root:

```powershell
Set-Location -LiteralPath 'E:\Project 2'
.\scripts\start-demo.bat
# In a separate terminal
.\scripts\check-health.bat
```

The batch launchers call Python directly and work with the current PowerShell execution policy. Pass `--mock` to start without Ollama, or `--reuse-infrastructure` when Compose is already healthy. Keep the launcher terminal open and press Ctrl+C there to stop its app processes. Docker volumes are preserved. To stop the Compose services separately, run `docker.exe compose --profile meetings stop` from the project root.

Create or refresh the experimental evidence using [evaluation commands](evaluation/README.md). Use the [demo checklist](docs/demo-checklist.md), [acceptance report](docs/final-acceptance-report.md), and [traceability matrix](docs/requirements-traceability.md). The real Google and Microsoft data checks remain deferred by the project owner.

## Manage connected applications

See the developer setup and demo-account checklists for [Google Workspace](docs/google-workspace.md) and [Microsoft Graph](docs/microsoft-graph.md).

Open **Settings → Connected Applications**. The catalog shows Gmail, Google Calendar, Google Drive, Microsoft Outlook, Microsoft Calendar, Google Tasks, and services awaiting scope review. Use **Use mock** to try an application without provider credentials. Mock permissions and the demo address stay separate from live grants. **Connect** and **Reconnect** send you to official provider consent pages when configured. An application lists actual granted scopes, credential expiry, connection errors and the last successful live read, if one has occurred.

**Integrations** provides email search, conversations, drafts, reviewed sends and primary-calendar availability and reviewed changes for supported Google and Microsoft grants. It also provides authorized read-only Drive retrieval. Existing shared grants remain usable. Disconnecting a shared grant requires confirmation and affects applications using that grant. Google Tasks remains open for evaluation. See [localhost provider setup](docs/live-integrations.md) and the [connector scope matrix](docs/connector-scope.md).
