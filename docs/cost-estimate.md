# Proposed cost strategy

Reconciled with the team's [original budget strategy](../budget.md), §§1–8. The project targets ₹0 incremental development spend. The proposed application stays on localhost for development, testing and evaluation, with approved live provider traffic only.

| Item | Planning estimate | Basis |
|---|---|---|
| Mock application, storage and workflows | ₹0 incremental subscription spend | Use existing hardware, local mock providers and locally hosted Compose services. Docker Desktop lists education use in its free eligibility. [Docker Windows installation and terms](https://docs.docker.com/desktop/setup/install/windows-install/#start-docker-desktop). |
| Speech and embeddings | ₹0 planned API spend | Start with CPU INT8 faster-whisper Base for multilingual trials and a small sentence-transformers embedding model after checking language needs. Measure before increasing model size. |
| Optional local LLM | ₹0 planned API spend | The observed 8 GiB GPU and 15.9 GiB RAM justify testing a small quantized model on its own before increasing context or running multiple models. Performance is unmeasured. |
| Live provider access | ₹100–₹400 estimated usage in the team's budget, subject to approval | The strategy estimates ₹50–₹200 each for API integration testing and the final demo, with a separate proposed credit reserve of ₹500–₹1,000. These are team planning figures. Verify rates, taxes, account requirements and quotas if a paid GPT provider is needed. Obtain approval before enabling billing. |
| Hardware, electricity, connectivity | Existing equipment and connection assumed | Downloads, disk space, electricity and internet have local costs. Estimate project electricity as average sampled kW × running hours × the team's ₹/kWh tariff if a cash total is required. |

Stage n8n, Valkey/Celery and Mailpit through local Compose as used. Run model inference on demand. Use short clips, cache models locally, bound prompt inputs, and preload synthetic fixtures for rehearsals. No rate card, billing setup or commitment is assumed. Confirm deployment/license details if the usage changes beyond the team's local academic project. [n8n Compose setup](https://docs.n8n.io/deploy/host-n8n/install-options/install-using-docker-compose.md).

The demo plan calls for a live rehearsal with approved accounts and an explicitly labeled offline mock fallback. Confirm Gmail, Calendar, Drive, Google Tasks and Microsoft Graph access individually. The budget excludes cloud hosting, managed data services and paid remote meeting bots.
