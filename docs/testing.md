# Test plan and records

Phase 0 collected environment command results. There is no application test suite yet. The first runtime gate is Docker engine access and the initial migration on PostgreSQL.

| Suite | Coverage and evidence |
|---|---|
| Pytest unit | Typed AI route/arguments, policy, transcript/meeting extraction, schedule calculations, chunking and citation selection |
| Pytest with Compose | Migration from empty database, database operations, RBAC/resource isolation, approval race/idempotency, stale vectors, provider errors, expired tokens, workflow restart and retries |
| Playwright in mock mode | Login/access denial, dashboard and navigation, draft/edit/approve/reject, calendar conflicts, voice review with a fixture, meeting upload, source-linked history, tasks/briefings/activity |
| Defensive security | Prompt injection in documents/emails, role and owner checks, limited uploads, audit redaction, CSRF and restricted origin checks |
| Live smoke | Use authorized test accounts. Separate live from normal CI, label real effects and record observed outcomes. Use least-privilege Gmail scopes, with scope availability confirmed before demo setup. [Gmail API scope guide](https://developers.google.com/workspace/gmail/api/auth/scopes). |
| Evaluation | Label queries and report retrieval at k; use reference transcript WER and transcription time; score summary/decision/action precision with cited evidence; measure cold/warm response and task latency on the demo host |

Use deterministic seeds, isolated sessions/workspaces and a fixed clock for routine tests. Record the actual command, date, mode, environment, expected and observed result for each run. Set benchmark acceptance targets after representative synthetic data and languages are agreed.

The academic review adds explicit acceptance checks for external identity verification, guide/admin policy changes and audit reports, meeting privacy through RAG, and declared DFD status transitions. Include a real authorization denial after an admin policy update. Test a Valkey/Celery worker restart and n8n retries against persisted PostgreSQL execution state. Verify authorized Google Tasks and any remaining agreed provider endpoints in separate live runs.

## Phase 1 verification commands

Run in the indicated folder.

| Scope | Commands |
|---|---|
| Compose syntax, root | `docker compose config --quiet` after creating the local environment. For syntax only before setup, use `docker compose --env-file .env.example config --quiet`. |
| PostgreSQL schema, backend | `\.venv\Scripts\python.exe -m alembic upgrade head` with the local Compose stack running. Set `$env:RUN_POSTGRES_TESTS = '1'` to include the real PostgreSQL read/write and readiness tests in Pytest. |
| Backend, backend | `\.venv\Scripts\python.exe -m pytest -q` and `\.venv\Scripts\python.exe -m ruff check .`. |
| Frontend, frontend | `npm.cmd run lint`, `npm.cmd run typecheck` and `npm.cmd run build`. |
| Browser, frontend | `npx.cmd playwright install chromium`, start both application servers, then `npm.cmd run test:e2e`. Set `$env:REQUIRE_FULL_READINESS = '1'` for the all-services-ready gate. |

Backend liveness tests verify a live service without dependencies. Readiness tests cover success, degraded dependencies and redaction. Browser tests compare the visible service states to a live FastAPI response in desktop and mobile profiles.

To use a compatible Chromium browser already installed on the machine, set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` to its executable path before running Playwright.

### Phase 1 results on 2026-12-11

| Check | Result |
|---|---|
| Docker Compose configuration | Passed. Three pinned images, loopback-only published ports, named volumes and health checks parsed. |
| PostgreSQL migration | Passed against PostgreSQL 17.12 in Docker Compose. Alembic reached `20261211_0001` and reported no schema drift. The earlier disposable PostgreSQL test passed as well. |
| Backend tests and lint | Eight tests passed against Compose, including PostgreSQL workspace insert/read with rollback and the PostgreSQL readiness regression test. Ruff and pip dependency checks passed. |
| Frontend build and lint | Next.js production build, TypeScript and ESLint passed. |
| Local API and browser | FastAPI liveness and full readiness returned HTTP 200. Both Playwright profiles passed against production Next.js and FastAPI with `REQUIRE_FULL_READINESS=1`. The earlier degraded-mode run confirmed HTTP 503 when dependencies were unavailable. |
| Full Compose readiness | Passed. Docker Desktop showed all three project containers running. FastAPI confirmed PostgreSQL, Qdrant and n8n ready over their published loopback ports. |

## Phase 2 verification

Build the frontend with `npm.cmd run build`. With Docker Compose running and Chromium installed through Playwright or configured with `PLAYWRIGHT_CHROMIUM_EXECUTABLE`, run these commands from the backend directory.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m tests.verify_phase2
```

The verifier creates a randomly named database on localhost PostgreSQL and applies both Alembic revisions. It checks schema drift, authentication, session revocation and expiry, Origin rejection, lockout, settings validation, role enforcement and cross-workspace isolation. It provisions distinct browser accounts for desktop and mobile, starts the production frontend and API on loopback, and checks both readiness and the sign-in, policy, workspace switch, settings and sign-out flow. Test accounts and their database are disposable. The configured local PostgreSQL account needs the ability to create a database.

### Phase 2 results on 2026-12-11

| Check | Result |
|---|---|
| Application database | Upgraded to `20261211_0002`. Alembic detected no schema drift. FastAPI reported all three dependencies ready. An anonymous dashboard request returned 401. |
| Backend | Eleven Pytest tests passed in the isolated PostgreSQL database. Ruff passed. |
| Frontend | Production Next.js build, ESLint and TypeScript passed. All four Playwright tests passed across desktop and mobile, covering service status and the complete workspace sign-in flow. |
| Optional Mailpit capture | Compose profile syntax passed. A checksum-verified native Mailpit v1.34.1 instance captured a synthetic SMTP message on loopback. |

## Phase 3 verification

After installing the updated backend lock file and building the frontend, run `.\.venv\Scripts\python.exe -m tests.verify_phase2` from the backend folder. The shared localhost verifier also provisions separate assistant accounts and runs the Phase 3 cases in the disposable PostgreSQL database. The cases cover validated LangGraph routes, rejected tool names and arguments, clarification context, conversation persistence across API restart, isolation by user and workspace, edit supersession, rejection, role changes after proposal and concurrent approval retries. Desktop and mobile browser cases reopen the persistent conversation and complete the edit, reject and approve flows.

### Phase 3 results on 2026-12-11

| Check | Result |
|---|---|
| PostgreSQL migration and readiness | Project database upgraded to `20261211_0003`. Alembic found no schema drift. The API reported PostgreSQL, Qdrant and n8n ready and rejected anonymous assistant access. |
| Backend | Sixteen Pytest tests passed in the disposable database. Concurrent approval attempts returned the same receipt with one audit record. Ruff and pip dependency checks passed. |
| Frontend | Next.js production build, ESLint and TypeScript passed. Six Playwright tests passed against localhost in desktop and mobile profiles. |
| Cleanup | The verifier shut down both test processes and removed the disposable PostgreSQL database. |

## Phase 4 verification

Run the shared localhost verifier from the backend folder using `.\.venv\Scripts\python.exe -m tests.verify_phase2` after building the frontend. It creates a disposable PostgreSQL database, inserts a Phase 3 approval before migration and checks its ownership and exact payload after the Phase 4 migration.

Productivity coverage exercises account-isolated mock inboxes, repeat-safe sample loading, draft edits, rejected sends, threaded reply receipts, day and seven-day calendar queries, timezone and all-day boundaries, conflict checks at approval, event revisions, task completion and deletion, and reminder scheduling and dismissal. The assistant cases use the same local providers. Browser tests exercise reply review, booking approval, and task and reminder controls on desktop and mobile.

### Phase 4 results on 2026-12-11

| Check | Verified result |
|---|---|
| Migration | Revision `20261211_0004` is active on localhost. The disposable upgrade preserved a Phase 3 proposal’s owner, workspace and exact value. Alembic reported no schema drift. |
| Backend | 20 tests passed. Ruff passed. Tests covered one simulated send across approval retries, conflicting bookings, declined actions, account isolation, all-day events, overdue tasks and linked reminder cleanup. |
| Frontend | Next.js production build, ESLint and TypeScript passed. Eight Playwright tests passed across desktop and mobile, including the inbox draft and approval, calendar availability and booking, and task/reminder screens. |
| Local services | FastAPI reported PostgreSQL, Qdrant and n8n ready. The productivity API required authentication. |

## Phase 5 verification

Build the frontend with `npm.cmd run build`. On Windows, run the following from the backend directory after the Whisper model is cached. The generated WAV feeds Chromium's synthetic microphone device.

```powershell
Set-Location -LiteralPath 'E:\Project 2\backend'
Add-Type -AssemblyName System.Speech
$fixtureDir = Join-Path (Split-Path -Parent (Get-Location).Path) '.local\voice-tests'
New-Item -ItemType Directory -Force -Path $fixtureDir | Out-Null
$env:PHASE5_AUDIO_FIXTURE = Join-Path $fixtureDir 'workspace-command.wav'
$env:HF_HUB_OFFLINE = '1'
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $speech.SetOutputToWaveFile($env:PHASE5_AUDIO_FIXTURE)
    $speech.Speak('Show workspace summary.')
} finally {
    $speech.Dispose()
}
.\.venv\Scripts\python.exe -m tests.verify_phase2
```

The browser checks cover microphone permission, release of the recording tracks, transcription through the local model, editing and explicit Send, local browser voice selection, and localhost WAV playback on Windows. The microphone fixture uses synthetic speech. The physical microphone and speaker are outside this automated check.

### Phase 5 measurements on 2026-12-11

The cached Base model transcribed the 2.74-second WAV as “Show workspace summary.” with English language detection and `HF_HUB_OFFLINE=1`. The direct CPU INT8 runs took about 5.7 seconds cold and 1.3 seconds warm on this machine. An actual Chromium MediaRecorder capture decoded to 16 kHz mono and completed the same browser workflow. Windows playback tests checked the RIFF/WAV response and let Chromium play the returned audio.

| Check | Verified result |
|---|---|
| Backend | 30 Pytest cases passed. Coverage includes media decoding, invalid recordings, upload limits, authentication and origin checks, and independent verification with the real cached Whisper Base model. Ruff and pip dependency checks passed. |
| Frontend | Production build, ESLint and TypeScript passed. Twelve Playwright cases passed across desktop Chromium and mobile Chromium emulation. Both end-to-end recording cases used the Windows fallback for actual audio playback after checking local browser voice selection with a test double. |
| Local services and cleanup | PostgreSQL, Qdrant and n8n reported ready. Alembic reported no schema drift. The project database was at `20261211_0004`, and the verifier removed its disposable database. |

## Phase 6 verification

Start the Valkey meetings profile and build the frontend. In the backend PowerShell terminal, enable real local broker verification. Generate the meeting WAV and microphone fixture with the Windows speech engine.

```powershell
Set-Location -LiteralPath 'E:\Project 2\backend'
$env:VERIFY_MEETINGS = '1'
$env:HF_HUB_OFFLINE = '1'
$fixtureDir = Join-Path (Split-Path -Parent (Get-Location).Path) '.local\voice-tests'
New-Item -ItemType Directory -Force -Path $fixtureDir | Out-Null
$env:PHASE6_AUDIO_FIXTURE = Join-Path $fixtureDir 'meeting-review.wav'
$env:PHASE5_AUDIO_FIXTURE = Join-Path $fixtureDir 'workspace-command.wav'
Add-Type -AssemblyName System.Speech
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $speech.SetOutputToWaveFile($env:PHASE6_AUDIO_FIXTURE)
    $speech.Speak('We decided to keep the existing budget. I will send the project report.')
    $speech.SetOutputToWaveFile($env:PHASE5_AUDIO_FIXTURE)
    $speech.Speak('Show workspace summary.')
} finally {
    $speech.Dispose()
}
.\.venv\Scripts\python.exe -m tests.verify_phase2
```

The verifier uses a disposable PostgreSQL database, temporary meeting storage and an isolated Valkey queue. It interrupts a running process after it claims a source, checks that a second process respects its lock, and resumes the source through Celery. The privacy checks cover member and cross-workspace scopes, duplicate uploads and approvals, required consent, source evidence, and task/reminder conversion. Browser tests use synthetic media and mobile Chromium emulation.

### Phase 6 results on 2026-12-11

| Check | Verified result |
|---|---|
| Backend | 33 Pytest cases passed. The synthetic meeting WAV produced an English transcript with timed evidence, a decision and an action item. The test interrupted a live process after its durable claim and resumed the source via an actual Celery worker connected to Valkey 8.1.13. |
| Browser | 14 Playwright tests passed. Desktop and mobile emulation exercised source uploads, evidence links, action review and task/reminder creation. Desktop also recorded and transcribed synthetic microphone audio through the meeting workflow. |
| Local services | PostgreSQL, Qdrant and n8n reported ready. Valkey answered PING. The project database is at revision `20261211_0005` with no schema drift. The verifier removed its temporary database and meeting files. |
| Static verification | Production build, TypeScript, ESLint, Ruff and pip dependency checks passed. |

## Phase 7 verification

Cache MiniLM using `python -m app.download_embeddings`, start the normal localhost dependencies and the Valkey meetings profile, and build the frontend. Use the Phase 6 synthetic fixtures and run the shared verifier with both worker checks enabled.

```powershell
Set-Location -LiteralPath 'E:\Project 2\backend'
$env:HF_HUB_OFFLINE = '1'
$env:VERIFY_MEETINGS = '1'
$env:VERIFY_KNOWLEDGE = '1'
.\.venv\Scripts\python.exe -m tests.verify_phase2
```

The verifier gives each run a disposable PostgreSQL database, Qdrant collection and worker queue. Phase 7 fixtures cover PDF page, DOCX paragraph and table, text line range, email, meeting transcript, meeting summary, and conversation provenance. It verifies private and workspace-shared permissions, live source revocation, duplicate uploads, abstention, Qdrant results with old document revisions, removal during indexing, and Assistant history after a citation becomes unavailable. The browser flow uses the real local embedding model and Qdrant, opens evidence links, and confirms that deleting a source removes access to its prior citations. The optional Ollama response contract uses a test double.

### Phase 7 results on 2026-12-11

| Check | Verified result |
|---|---|
| Backend | 36 Pytest cases passed. Real MiniLM and Qdrant retrieval covered all supported inputs, live permission changes, stale citations and removal racing with indexing. The optional Ollama adapter was checked with a mock loopback response. |
| Browser | 16 Playwright tests passed with desktop and mobile Chromium profiles. The Knowledge workflow indexed text through the Celery worker backed by Valkey, opened the cited passage, showed it in Assistant, and removed access after deletion. |
| Readiness and migrations | PostgreSQL, Qdrant and n8n reported ready. Valkey answered PING. The local project database is at `20261211_0006`, and Alembic found no schema drift. |
| Static verification | Production build, ESLint, TypeScript, Ruff and pip checks passed. |

The CPU smoke test produced 384-dimensional vectors. The budget question scored 0.571 against the matching budget fact and 0.016 against an unrelated marine fact. The measured cold load and encoding took about 0.17 seconds on this machine.

## Phase 8 verification

Run the normal localhost Compose profile with Valkey, build the frontend, and install/publish the n8n workflows as described in the [local n8n guide](../infrastructure/n8n/README.md). The installer smoke command executes each of the four published workflow IDs. Confirm that the project database records a tick for each kind and that the n8n database role can execute the trigger function but cannot read user data.

Run the disposable verifier with the Phase 5 and Phase 6 synthetic audio fixtures and the following worker settings.

```powershell
Set-Location -LiteralPath 'E:\Project 2\backend'
$env:HF_HUB_OFFLINE = '1'
$env:VERIFY_MEETINGS = '1'
$env:VERIFY_KNOWLEDGE = '1'
$env:VERIFY_WORKFLOWS = '1'
.\.venv\Scripts\python.exe -m tests.verify_phase2
```

The scheduled workflow test advances a controlled clock through a briefing, meeting preparation, failed lookup and retry, source processing, review pause, task/reminder approval, draft creation, summary indexing, and worker restart. It verifies cross-account access denial, no mock send before approval, and notification deduplication. Browser tests run briefings, preparation and reminder scans through the application and Celery worker.

### Phase 8 results on 2026-12-11

| Check | Verified result |
|---|---|
| Actual n8n | All four workflows were published and manually executed on the local n8n instance. The PostgreSQL history showed recurring ticks from all four schedules. The application worker consumed each trigger kind, and the n8n role could enqueue work but could not read application records. |
| Backend | 39 Pytest tests passed. Verified timezone day boundaries, fixture generation from scheduled and manual triggers, live authorization, retries, restart from a checkpoint, no send before approval, and notification deduplication. |
| Browser | 18 Playwright tests passed across desktop and mobile Chromium. The browser exercised an executive briefing, meeting preparation and an in-app reminder through the local Celery worker. |
| Services and migration | PostgreSQL, Qdrant and n8n reported ready, Valkey responded, and Alembic found no schema drift at `20261211_0007`. Temporary databases and Qdrant collections were removed. |
| Static checks | Production build, TypeScript, ESLint and Ruff passed. |

## Phase 9 localhost verification

With the usual disposable database verifier, set `VERIFY_INTEGRATIONS=1` to run the Playwright flow with synthetic Google consent and Gmail. The backend checks exercise Google sign-in and linking, OAuth PKCE, cookie and replay controls, encryption and refresh, Google and Graph read/write contracts, approval scope, stale event versions, and no replay after ambiguous sends. The Responses API contract test covers strict tool routing and attempts to return an unsupported write intent. Live account setup and the remaining provider smoke tests are documented in [Phase 9 localhost setup](live-integrations.md).

### Phase 9 localhost results on 2026-12-12

| Check | Result |
|---|---|
| Backend | 41 Pytest cases passed, including synthetic Gmail and Graph sends, Google and Microsoft calendar creation/change/cancellation, stale event versions and retry-safe outcomes, plus the structured OpenAI API contract. |
| Browser | 20 Playwright tests passed in desktop and mobile Chromium. The new tests followed a synthetic Google consent redirect through the actual localhost callback, then confirmed an exact Gmail proposal. |
| Configuration | The project database is at `20261212_0008`, schema parity passed, local dependencies reported ready, and the default Assistant mode remains mock. |
| Live provider verification | Pending dedicated Google and Microsoft credentials and approved OpenAI usage. |

## Phase 9A localhost account verification

Build the frontend and run the isolated PostgreSQL and browser verifier with `python -m tests.verify_phase2` from `backend`. Set `VERIFY_INTEGRATIONS=1` to include the synthetic Google sign-in and sign-up flows. The verifier migrates an older user, workspace and administrator session, then checks the new column defaults and retained membership. The account suite exercises validation, concurrent duplicate registration, owner/Executive role separation, same-origin enforcement, incorrect passwords, session rotation, private conversation access across workspaces, audit event scope, Google email collision, and replayed OAuth state.

### Phase 9A results on 2026-12-12

| Check | Result |
|---|---|
| Backend | 46 Pytest tests passed against disposable localhost PostgreSQL. The new tests covered duplicate registration under concurrent requests, wrong passwords, unauthorized and cross-workspace requests, role escalation, audit scope, and password-driven session revocation. |
| Browser | 20 existing regression checks and all four focused Phase 9A Playwright checks passed across desktop Chromium and mobile emulation. The initial account run needed locator and navigation fixes. The focused rerun verified local registration, setup routing, profile and password changes, duplicate handling, and synthetic Google sign-up. The server-rendered credential forms use POST and disable inputs until hydration. |
| Build and database | Ruff, ESLint, TypeScript, Next.js production build, pip dependency checks, and Alembic schema parity passed. Migration `20261212_0009` was applied to the project database with existing user and membership counts preserved. The API readiness check returned HTTP 200. |
| Limitations | Google account tests used a synthetic OAuth provider. The project has no Google OAuth credentials configured. The later recovery addendum covers localhost test inboxes. |

### Phase 9A password recovery addendum

Use a disposable PostgreSQL verifier and an isolated Mailpit instance on loopback. Set `ACCOUNT_MAIL_PORT` to its SMTP port and `ACCOUNT_MAIL_TEST_URL` to its HTTP origin. Run `account-recovery.spec.ts` in the desktop and mobile Playwright projects. The test fetches email through Mailpit, follows the actual verification and reset links, checks session revocation and signs back in with the replacement password. The backend suite checks cross-account verification, uniform request responses, resend throttling, expired/replaced/replayed tokens, concurrent consumption, and same-origin enforcement.

| Check | Result |
|---|---|
| Pytest | 45 passed and 4 skipped. The skipped checks were optional meeting, knowledge and workflow tests outside this recovery run. |
| Browser | 10 passed on desktop and mobile Chromium, including both real SMTP recovery flows and the existing registration, sign-in, workspace role and Google integration checks. |
| Services | Mailpit v1.34.1 accepted real SMTP on loopback and exposed the test inbox through its API. Ruff, ESLint, TypeScript, the Next.js production build and migration schema parity passed. |
| Availability | Use the README setup to enable test mail. Mailpit verifies the local capture inbox for `@example.test` addresses. No external messages were sent. |

## Phase 9B localhost verification

Build the frontend, run the isolated backend/browser verifier with `VERIFY_INTEGRATIONS=1`, and exercise the app catalog and onboarding on desktop and mobile Chromium. The OAuth fixture intercepts consent, checks S256 PKCE and application scopes, and calls the real local callback. Run the full regression with meetings, knowledge, workflows, speech fixtures and loopback Mailpit enabled to cover earlier functionality.

| Check | Result |
|---|---|
| Backend | 51 passed. Covered step ordering and completion, mock and live workspace isolation, callback replay, incomplete scopes, permission audits, refresh, synchronization evidence and disconnect during consent. The focused backend rerun passed both cases with full scope loss and legacy fallback suppression. |
| Browser | 30 passed across desktop and mobile Chromium. All six final focused onboarding and integration checks passed, including mock resume, permission review, Settings, per-application Google consent and live approval regression. |
| Build and migration | Ruff, ESLint, TypeScript and the production build passed. Alembic verified schema parity. The project database is at revision `20261212_0011`. Existing users and provider IDs were preserved. |
| Live scope | Provider results were synthetic. Drive and Tasks data workflows and official demo-account verification await Phase 9E. |

## Phase 9C verification

Use the isolated `tests.verify_phase2` runner for Pytest and Playwright. Earlier demo fixtures seed grants inside the disposable test database only. New self-registered owner fixtures start with no grants. Test concurrent approval, immutable replacement, expiry, exact receipt, admin isolation, denied and revoked capabilities, permission request deduplication, live OAuth plus internal grants, and blocked workflows and assistant tools. The suite uses synthetic upstream responses, local Valkey, Qdrant and n8n health, and loopback Mailpit.

| Check | Result |
|---|---|
| Backend | 54 tests passed on PostgreSQL 17. The final capability, live, assistant and workflow rerun passed all 10 tests. |
| Browser | All 32 distinct desktop/mobile browser scenarios passed across runs. The full run passed 27. The final focused run passed all eight checks after correcting case-sensitive selectors and hardening the onboarding buttons before hydration. This covered all five earlier failures. |
| Build and schema | Ruff, ESLint, TypeScript, Next.js production build and Alembic schema parity passed. |
| Project database | Applied `20261212_0012` on the existing project volume through host port `55432`. Alembic found no schema drift. Existing account, workspace, membership and approval counts matched, readiness returned HTTP 200, and both Phase 9C endpoints rejected anonymous requests. |

The post-migration duplicate scan found zero duplicate groups and zero recorded processing failures in the active local database. The scan found no user, workspace, approval or workflow-run rows in that database. Seven focused PostgreSQL tests passed after the approval retry fix. They cover an identical edit replay returning its existing replacement, a changed replay returning HTTP 409, and an edit request ID being rejected when reused to propose an independent action.

### Phase 10 final acceptance verification

The final disposable run passed **65 backend tests and 38 desktop/mobile Playwright tests**. Ruff, ESLint, TypeScript and the Next.js production build passed. Alembic reported no schema drift and Project 2 PostgreSQL remained at `20261212_0014`. The first dependency-patched rerun caught a trailing date being inferred for an unnamed commitment. The final suite passed after limiting the added date rule to named commitments.

The Windows launcher was tested with the existing Compose services through application shutdown and restart. The synthetic workspace rehearsal passed all seven groups, covering default-deny permissions, a mock connection, approval and rejection, a repeated decision, actual local synthetic audio, RAG citations, four workflows and audit history. The final signed-in Ollama smoke created a pending proposal after restart. Live external operations remained deferred.

[Rehearsal CSV](../evaluation/results/demo-rehearsal.csv) · [Local service and tick evidence](../evaluation/results/local-services.json) · [Model smoke](../evaluation/results/ollama-app-smoke.json) · [Final acceptance record](final-acceptance-report.md)

### Phase 9H complete system verification

The disposable `python -m tests.verify_phase2` run uses Chromium desktop and mobile projects, synthetic voice and meeting recordings, Mailpit, locally cached Whisper and embeddings, and simulated Google and Microsoft transports. Enable `VERIFY_INTEGRATIONS`, `VERIFY_MEETINGS`, `VERIFY_KNOWLEDGE` and `VERIFY_WORKFLOWS` for full coverage.

- The complete backend run passed 64 tests and the final focused backend run passed 11. Covers registration, login and workspace creation, onboarding, permission review, linked applications, typed and spoken commands, meeting processing, cited retrieval, approval and rejection, and audit views. Ruff, ESLint, TypeScript and the production build passed. Alembic reported no schema drift.
- The connected workflow test covers all four schedule branches, owner isolation, a provider 401 and refresh, expired credentials, network failure and retry, calendar disconnection, revocation, and duplicate proposals, dispatch and reminders.
- The connected browser case covers Google consent, provider records, Assistant source selection, and a calendar proposal appearing in the Approval Centre. Microsoft OAuth and reviewed actions use the existing simulated fixtures. The first broad browser run passed 34 of 36. The Outlook test matched two pending approval buttons once the Google calendar proposal existed. After scoping the selector to the Outlook reply, all four focused connected-provider cases and all 36 cases in a fresh full desktop/mobile run passed. The final connected backend smoke also passed after adding a check for how failed briefing access is recorded.
- Confirmed Project 2 PostgreSQL at `20261212_0014`, API and UI readiness, and current n8n ticks for daily, prep, post and reminders. Ran a real signed-in Ollama Qwen3 4B query and verified its request ID replay did not cause a second inference. A separate draft used planning and generation calls and remained pending approval. All three actual calls reported 458 input and 92 output tokens. No paid API calls.
- By the project owner’s direction, live Google data operations are deferred and Microsoft Graph live testing stays deferred. No third-party email or calendar write was performed in this phase.

### Phase 9G Microsoft Graph verification

Run the disposable database verifier from `backend` with `VERIFY_INTEGRATIONS=1`. The integration fixture uses synthetic Google and Microsoft OAuth and Graph responses. The Outlook browser case exercises separate delegated consent grants, search, a scoped conversation, a local reply draft, calendar availability, and an explicit approval and acceptance receipt. The database-backed tests exercise workspace isolation, token refresh (including a provider 401), incorrect reply recipients, exact approval fingerprints, duplicate dispatch prevention, approved event changes and cancellation, conflicts, and authorization outcomes. The calendar contract also checks safe pagination and rejects a continuation URL from a foreign host.

The full disposable PostgreSQL run passed 61 backend tests. A focused run against the final backend passed 11 integration, onboarding, and capability tests, including the two Graph pagination cases. All 36 browser tests passed across desktop and mobile Chromium. After rebuilding the final frontend, all four focused Google and Microsoft browser tests passed on desktop and mobile. Alembic schema parity passed, and this phase added no migration.

The dedicated-account steps are in [Microsoft Graph on localhost](microsoft-graph.md). Live Microsoft testing is deferred until after the rest of the project is complete, per the project owner. No actual Microsoft records were accessed or changed during the simulated verification.

## Phase 9F Google Workspace verification

- The backend regression passed all 61 cases. The focused integration and security suite passed all nine cases. The last Google-specific rerun passed both scenarios, including a revoked Calendar read grant blocking a pending approved write.
- All 34 desktop/mobile browser scenarios passed in a clean full rerun. Two Drive onboarding fixtures initially expected the former metadata-only scope. Both passed after updating the fixture to assert the exact application-specific read-only scope. The focused Google/onboarding rerun also passed all six cases.
- The synthetic Google contract covers PKCE, per-app scopes, a 401-triggered token refresh, inbox search, plain-text thread retrieval, pinned and individually approved replies, duplicate prevention, primary-calendar conflict detection, successful calendar creation, stale edit protections, Drive PDF export, unavailable files, and confirmed account revocation. No provider body data appeared in the audit report. Ruff, dependency checks, ESLint, TypeScript, the production build, and Alembic schema parity passed.
- With the configured Google client, the actual anonymous OAuth endpoint returned HTTP 302 and moved to Google's sign-in entry. Local API and browser readiness returned HTTP 200. The project audit records successful Google registration and sign-in. One Google connection callback returned a sanitized authorization denial. Gmail, Calendar, and Drive were still set to Mock, and there were no stored live application grants. Authenticated Gmail, Calendar, Drive, and revocation acceptance still require application-specific demo consent. No Gmail, Calendar, or Drive operation was dispatched against the live account.

### Phase 9E local model verification

- The full backend regression passed 58 tests. The focused run after switching to per-tool schema branches passed 14 tests, including the added meeting-source revocation and concurrent quota checks. All 59 distinct backend scenarios passed across runs. All 34 desktop and mobile Playwright scenarios passed in the broad deterministic-mode run. Ruff, dependency checks, Alembic schema parity, ESLint, TypeScript and the Next.js production build passed.
- Migration `20261212_0014` was applied to `executive_ai` on port `55432`. Existing account, workspace and audit counts were preserved.
- Live Ollama `0.40.21` ran `qwen3:4b` on loopback. The first smoke request produced invalid tool fields and the backend rejected it. After reviewing a synthetic diagnostic response, the plan schema switched to per-tool branches. The final smoke completed three actual model requests in an isolated database. Ollama reported 485 input and 142 output tokens. Workspace retrieval succeeded, the model-produced email remained pending until the test rejected it, and repeating the same request ID added no inference or execution. The three completions appeared in Audit & Activity with local mode. No hosted API calls took place.

### Phase 9D localhost verification

Run the existing disposable verifier with the meeting, Knowledge, workflow and synthetic provider flags. Use the local account Mailpit instance and the two checked-in test procedures for generating synthetic voice and meeting fixtures. The Phase 9D tests include date bounds across DST, session and workspace authorization, administrator confidentiality, duplicate-free execution, provider uncertainty, metadata-only exports and PostgreSQL append-only enforcement. Browser coverage includes the timeline, filters, usable event details, CSV and printable output on desktop and mobile.

- PostgreSQL revision `20261212_0013` was applied to Project 2 on `55432`. Audit, user and workspace row counts were preserved. Alembic reported no drift, and both database audit protections were enabled. The API readiness check returned HTTP 200 and anonymous audit and export requests returned HTTP 401. Fresh n8n ticks were present for all four schedules.
- The broad backend run passed 55 of 56 scenarios. One concurrent reset-link claim timed out. Password derivation now occurs before taking the account lock, and link validation and consumption still happen under that lock. The focused reruns passed the concurrent reset, audit, capability, workflow and provider checks. All 56 backend scenarios passed across runs. Ruff and dependency checks passed.
- All 34 browser scenarios passed in a full desktop/mobile Chromium run using full Chrome, local audio fixtures, and an isolated Mailpit inbox. ESLint, TypeScript, and the Next.js production build passed. Google and Microsoft responses used synthetic transports.

### Fresh Phase 0–9C localhost recheck

- Cross-checked the abstract and seven report figures with the Phase 0 requirements and plan. Checked 81 OpenAPI operations and four n8n workflow definitions for duplicate IDs. None were found.
- The backend suite passed 53 tests with the meeting audio check skipped. The meeting audio check passed separately with the synthetic WAV fixture. Ruff, dependency checks, ESLint, TypeScript, the Next.js production build and Alembic schema parity passed.
- The broad browser run passed 30 of 32 Chromium scenarios. Both synthetic microphone scenarios passed on a focused desktop/mobile rerun with full Chrome. The test now checks the fallback WAV bytes in the browser before asserting playback. Full Chrome supported fake microphone capture, and direct Windows speech synthesis also returned a valid WAV.
- Project 2 PostgreSQL on `55432` reports `executive_ai` at `20261212_0012` with zero users, workspaces or approvals. The separate starter supplies ports `3000`, `8000` and `5432`. Earlier starter account rows were not inspected. The project database recorded all four n8n tick types, with no recorded tick errors and no new tick observed during this check.
