# Demonstration checklist

## Before the assessors arrive

- Open Docker Desktop in Linux containers mode and confirm the intended Compose project. Avoid port collisions with the earlier starter stack.
- Start the production-build demo with [the Windows commands](../README.md#phase-10-demonstration-launcher). Check FastAPI, PostgreSQL, Qdrant, n8n, Valkey, the worker, and the frontend.
- Check the cache for Whisper and MiniLM. For the local model route, verify downloaded Qwen3 4B and make a rehearsal request.
- Open the synthetic demo workspace. Use a separate browser context for showing registration, since registration creates a distinct workspace.
- Check the source selector in Assistant and Workflows. Use Mock for mail and calendar in the approved rehearsal. Verify there is one pending draft and one rejected action in Approval Centre.
- Check microphone permission and replay the prepared synthetic recording as a backup. Keep the raw WAV and the transcript available.
- Open one relevant indexed document, the most recent workflow results, and Audit & Activity. Use timer-controlled manual workflow runs during the demonstration.
- Export an audit CSV using synthetic data only. Avoid showing OAuth secrets, configuration files, or personal accounts.

## 5-minute version

Show onboarding and the workspace, demonstrate one speech-to-draft request, reject the draft, show a budget citation and open the audit trail. End with the real local Ollama proof and explicit provider status.

## 10-minute version

Add the daily briefing, approved mock calendar creation with a conflict check, meeting audio/transcript review, action-to-task conversion, and the pre-meeting workflow.

## 15-minute version

Cover all twelve scenarios in the full walkthrough. Show each n8n trigger, live worker history and the mock backup. Demonstrate denial, retry and repeat execution prevention. End with measured results and unresolved live acceptance.

## Backup

Use a fresh browser context with the synthetic account. Run the mock-only launcher, use cached recordings, and trigger local workflow runs manually. Present the raw evidence and clearly describe which checks were completed on the running instance.
