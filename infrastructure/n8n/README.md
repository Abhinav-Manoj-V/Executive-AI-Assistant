# Local n8n workflows

The root Compose stack runs n8n on loopback, with its editor and configuration in the named n8n volume. The four workflow exports are in `workflows/`. Each provides a manual trigger and a published schedule.

| Workflow | Schedule | What the application does |
|---|---|---|
| Executive briefing | Every five minutes | Generate one daily briefing per workspace account after 08:00 in the account’s time zone. |
| Meeting preparation | Every five minutes | Prepare briefs for owned calendar events beginning within 90 minutes. Revisions have separate run keys. |
| Meeting follow-ups | Every minute | Start one run per meeting source, wait for transcription and action review, draft a follow-up, and index the private meeting summary. |
| Reminders and overdue tasks | Every minute | Deliver one in-app notification per due reminder, overdue task deadline, or upcoming meeting occurrence. |

## Import, publish and verify

From the project root, start the existing services. From the backend directory use the Python installer. The `--smoke` flag executes each workflow manually after publishing. It assigns the CLI an unused task-broker port inside the container while the main service runs. If a previous attempt successfully imported the credential and workflows, use `--publish-only --smoke` to resume at publishing.

```powershell
Set-Location -LiteralPath 'E:\Project 2'
docker compose --profile meetings up -d --wait
Set-Location -LiteralPath 'E:\Project 2\backend'
.\.venv\Scripts\python.exe -m app.configure_workflow_queue --smoke
```

Audit & Activity records scheduled work after the application worker creates and processes a workspace-scoped run. Its queued and terminal records share the run ID. An n8n tick can produce several authorized runs, and a tick without authorized work produces no workspace activity. Retrying a failed run records a separate attempt without counting it as completed.

The installer uses the local database owner to grant a dedicated PostgreSQL login access to `public.enqueue_workflow_tick(text)`. That role cannot read or edit application tables. The installer sends the credential to n8n's credential store through standard input. Its generated password stays in ignored local storage. The node can queue only an allowlisted kind and receives a Boolean result. It never receives private content or selects a workspace or recipient.

The existing Celery worker and beat processes consume queued ticks when running. For a single local process that also handles meeting and knowledge jobs, start `python -m app.meeting_worker` in the backend virtual environment. Use the Workflows page to inspect run status and checkpoints, retry failures, open meeting reviews, and request approval for a mock email.

[n8n Server CLI](https://docs.n8n.io/deploy/host-n8n/configure-n8n/use-the-command-line.md) · [Schedule Trigger](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/) · [Postgres node](https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.postgres/)
