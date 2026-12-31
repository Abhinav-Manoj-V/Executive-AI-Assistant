# Project progress

| Milestone | Status |
|---|---|
| Phase 0 planning and academic review | Complete and approved by the team. |
| Phase 1 foundation | Complete. Local Git, Next.js status page, FastAPI, Alembic, locked dependencies, Docker Compose and setup instructions are in place. |
| Phase 1 backend and migration | Migration revision `20261211_0001` is applied to the Compose PostgreSQL database, with no schema drift. Eight backend tests and Ruff passed. |
| Phase 1 full-stack verification | Complete. FastAPI returned HTTP 200 with PostgreSQL, Qdrant and n8n ready. Next.js production build, TypeScript, ESLint and both desktop/mobile Playwright checks passed. |
| Phase 2 authentication and dashboard | Complete. Local sign-in, session revocation, workspace-scoped roles and dashboard, settings, administrator policy, and audit activity. |
| Phase 2 verification | Eleven backend and four desktop/mobile browser tests passed against localhost Compose dependencies. Migration `20261211_0002` is applied to the project database. |
| Phase 3 AI assistant | Complete. Persistent workspace-scoped conversations, LangGraph typed routing, deterministic mock provider, and versioned action approvals. |
| Phase 3 verification | Sixteen backend and six desktop/mobile browser tests passed. Migration `20261211_0003` is applied to the project database. |
| Phase 4 productivity | Complete. Mock inbox, threads, draft replies, Sent, calendar and approvals, and local tasks/reminders are working through the UI and assistant. |
| Phase 4 verification | Twenty backend and eight desktop/mobile browser tests passed. Migration `20261211_0004` is applied to the project database. |
| Phase 5 voice | Complete. Microphone recording, local Whisper Base transcription, editable transcript drafts, and local reply playback are available in Assistant. |
| Phase 5 verification | 30 backend tests and 12 desktop/mobile browser tests passed. PostgreSQL, Qdrant and n8n reported ready. Phase 5 required no schema migration. |
| Phase 6 meeting intelligence | Complete. Scoped meeting history, consent-based recording and uploads, offline transcripts, source-linked extraction, and reviewed task/reminder conversion are available on localhost. |
| Phase 6 verification | 33 backend tests and 14 desktop/mobile browser tests passed. The actual Valkey broker and Celery worker recovered an interrupted source. Migration `20261211_0005` is applied. |
| Phase 7 local knowledge | Complete. PDF, DOCX, text and permitted internal sources use local embeddings and Qdrant. Knowledge and Assistant show exact cited excerpts and withdraw access when source permissions or versions change. |
| Phase 7 verification | 36 backend tests and 16 desktop/mobile browser tests passed. Migration `20261211_0006` is applied. |
| Phase 8 local workflows | Complete. n8n drives executive briefings, meeting preparation, post-meeting review and follow-up, and in-app notification scans. Workflow history, checkpoints and retries are available from the dashboard. |
| Phase 8 verification | 39 backend tests and 18 desktop/mobile browser tests passed. All four published n8n schedules produced recurring PostgreSQL ticks. Migration `20261211_0007` is applied. |
| Phase 9A account management | Complete on localhost. Registration creates an owned personal Executive workspace. Profile, password and session management, setup routing and account audit events are available. Revision `20261212_0009` is applied. |
| Phase 9A verification | 46 backend tests and 24 desktop/mobile browser tests passed. Google consent and registration used synthetic responses. Live Google credentials remain unavailable. |
| Phase 9A recovery addendum | Local test-inbox verification and password reset through Mailpit are available. Revision `20261212_0010` is applied. Verification passed for 10 focused browser tests and 45 backend tests. External recovery is unavailable. |
| Phase 9B onboarding and applications | Complete on localhost. Welcome, optional connections, permission review and dashboard routing are persisted. The application catalog shows mock and live grants, scopes, credential expiry, connection failures and last successful reads. Revision `20261212_0011` is applied. |
| Phase 9B verification | 51 backend tests and 30 desktop/mobile browser tests passed. OAuth callbacks and refresh used synthetic responses. |
| Phase 9C executive permissions and Approval Centre | Implemented and verified on isolated localhost PostgreSQL. Owners review capabilities and sensitive operations. Actions check grant versions again before execution. |
| Phase 9C verification | 54 backend tests passed. All 32 distinct desktop/mobile browser scenarios passed across runs. The full run passed 27. The final focused run passed all eight checks after correcting case-sensitive selectors and hardening the onboarding buttons before hydration. This covered all five earlier failures. |
| Phase 9C project migration | Applied revision `20261212_0012` to the existing project database on `127.0.0.1:55432`. Port `5432` is occupied by a separate service. Existing account, workspace, membership and approval counts were preserved. API readiness returned HTTP 200. |
| Phase 9D Audit & Activity | Complete on localhost. Added append-only scoped activity, a timezone-aware timeline and daily summary, CSV and printable exports, and a restricted administrator report. Migration `20261212_0013` is applied. |
| Phase 9D verification | All 56 backend scenarios passed across runs and all 34 desktop/mobile browser scenarios passed in the broad browser run. PostgreSQL schema and audit protections were verified. |
| Phase 9E Real LLM integration | Complete on localhost. Ollama Qwen3 4B is selected in this checkout. Tested three real local inferences, 59 distinct backend scenarios across runs and 34 browser scenarios. Revision `20261212_0014` is applied. Hosted OpenAI verification remains available with separate approval and credentials. |
| Phase 9F Google Workspace | Implemented and locally verified. Gmail search, threads and approved replies, Google Calendar availability and guarded writes, read-only Drive downloads, and consent revocation are available. Live acceptance awaits dedicated demo-account consent. |
| Phase 9F pre-existing connected-service adapters | Implemented on localhost. Google sign-in and OAuth connectors, Gmail and Calendar, Microsoft Graph mail/calendar, and the configurable OpenAI adapter use the existing local application and review rules. Migration `20261212_0008` was applied during the earlier work. |
| Previous local adapter verification | 41 backend tests and 20 browser tests passed with synthetic provider responses. |
| Phase 9F live Google verification | Verified successful live Google account registration and sign-in. Gmail, Calendar and Drive data verification still needs application-specific consent from a dedicated Google demo account. |
| Phase 9G Microsoft Graph | Outlook inbox and search, conversations and local drafts, approved send and reply, and primary-calendar conflict checks are implemented. The Entra setup and [connector scope](connector-scope.md) are documented. The project owner deferred live Microsoft account setup and verification until after the rest of the project is complete because the account could not be linked to Microsoft Entra. |
| Phase 9G verification | 61 backend and 36 desktop/mobile browser regression tests passed. The focused runs passed 11 backend and four browser tests. Microsoft authorization and writes used synthetic provider responses. |
| Phase 9H integrated system | Local Assistant provider selection and all four connected workflow paths are implemented. Live workspace grants and executive capability versions are checked before provider reads or proposed follow-ups. |
| Phase 9H regression | All 64 backend tests and all 36 desktop/mobile browser cases passed. The first browser run exposed an ambiguous Outlook approval selector. The scoped selector passed in a focused rerun and in a fresh full browser run. Eleven focused backend checks and the final connected-workflow smoke also passed. |
| Phase 9H real verification | Local Ollama Qwen3 4B completed a signed-in Assistant query and generated an email draft that stayed pending approval. The n8n readiness endpoint and recurring ticks for all four schedules were observed. Google data verification was skipped at the owner’s request. Microsoft Entra and Graph live verification remain deferred. |
| Phase 10 localhost release candidate | Completed the approved local scope. The final disposable run passed 65 backend and 38 desktop/mobile browser tests. Windows application restart and the synthetic demo rehearsal passed. |
| Phase 10 measured evidence | Actual local Ollama draft, Qdrant retrieval, Whisper, meeting extraction, dependency review, performance and all four n8n schedule types recorded. Live Google/Microsoft testing remains deferred at the owner’s direction. |
| Final acceptance gate | Awaiting owner acceptance of the localhost demonstration. The strict real-provider submission gate remains open. |

See [testing](testing.md), [development log](development-log.md), [academic review](academic-review.md), and [development plan](development-plan.md).
