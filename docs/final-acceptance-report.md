# Phase 10 final acceptance record

Project 2 is prepared for a localhost KTU demonstration in mock provider mode with actual local Ollama inference. Google Workspace and Microsoft Graph live data acceptance were deferred explicitly by the project owner. The brief’s strict final-submission requirement for authorized real email and calendar operations therefore remains open.

### Evidence at the stop point

- **65 backend and 38 desktop/mobile browser tests passed.** Production build, lint, type checks and scoped dependency scans passed.
- The matrix records **34 of 42** requirements as verified in their declared mode. Three are partial, two explicitly deferred, one unverified, one missing and one blocked by an external dependency.
- The Windows shutdown/restart and synthetic rehearsal passed. PostgreSQL remains at head `20261212_0014` and all four scheduled n8n queue tick types were observed.
- Local inference generated a pending mock email draft after restart. API expenses were **US$0**. Hardware, time and electricity were unmetered.

| Gate | Verification route |
|---|---|
| Account and workspace | Automated registration, duplicate-input, sign-in/session, onboarding, profile, recovery and owner isolation checks. |
| Assistant | Typed LangGraph tools, text/audio, save/reopen conversation, authorized context, and mock or simulated-provider proposals. Real Ollama uses synthetic input. |
| Productivity and meeting | Mock inbox, reviewed calendar/task/email actions, consented synthetic audio, indexed documents and review-to-reminder flow. |
| Workflow and audit | Real n8n queue-tick observation, durable mock workflow outputs and synthetic connected-provider failure/retry cases. Scoped audit and outcome tests. |
| Security and dependencies | Server-side scope and approval tests, refreshed package scan and explicit findings. |
| Windows operations | Process launcher, health check, stop and restart proof, migration head and demonstration rehearsal. |
| Experimental evidence | Controlled data, raw CSVs, reproducible method and graphs. Human productivity and independent meeting-annotation studies remain open. |
| Real external acceptance | **Deferred**. No Phase 10 unaudited or real external mail/calendar operation was executed. |

## Deliverables

- Runtime changes in `backend/app` cover typed routes, speech normalization, meeting extraction, settings and provider behavior. The frontend adds theme selection and overlapping-request prevention for workflow refresh. Backend and browser regression fixtures cover the updated behavior.
- The root README and AGENTS describe launch and acceptance. The files in `scripts` provide startup, shutdown, health and a batch entry point. `evaluation` holds the fixture, reproducible runs, rehearsal and observed evidence.
- The documentation covers architecture, database and API behavior, requirements, decisions, security, performance, evaluation, budget, troubleshooting, three demo timelines, and a suggested four-person viva rotation.

[Traceability](requirements-traceability.md) · [Test evidence](testing.md) · [Security review](security-review.md) · [Performance](performance-report.md) · [Experimental results](experimental-results.md) · [Issues](known-limitations.md) · [Demo](demo-guide.md)
