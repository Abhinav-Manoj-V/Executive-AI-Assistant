# Assistant LLM on localhost

Phase 9E provides three Assistant modes. The deterministic mock has no model dependency. Ollama runs a downloaded model on loopback. OpenAI uses the Responses API and requires explicit approval for hosted usage. Restore mock operation by setting `ASSISTANT_PROVIDER=mock` and restarting FastAPI.

## Provider choice

The lowest-cost option for this workstation is local Ollama with `qwen3:4b`. It has no per-request fee. The machine reports an AMD Ryzen 5 5600X, 15.9 GiB RAM, and an RTX 3050 with 8 GiB VRAM. The tagged 2.5 GB Q4_K_M model is a reasonable first fit with a 4,096-token context, although working memory also depends on the runner, OS and GPU access. [Qwen3 4B model](https://ollama.com/library/qwen3:4b) · [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Ollama Chat API](https://docs.ollama.com/api/chat)

As checked on December 12, 2026, GPT-6 Luna is the inexpensive hosted option evaluated for this adapter. Standard short-context prices are US$0.10 input and US$0.50 output per million tokens. The model supports Responses, function calling and structured output. OpenAI lists 5,000 requests and 2,000,000 tokens per minute on its Build tier and no free tier for this model. Actual limits and API access depend on the project. Gemini offers a free tier on supported models, with usage limits and different data terms. It was evaluated as a pricing alternative. [OpenAI model and rate limits](https://developers.openai.com/api/docs/models/gpt-6-luna) · [OpenAI pricing](https://developers.openai.com/api/docs/pricing) · [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)

## Configure local mode

Start Ollama at `127.0.0.1:11434`, download `qwen3:4b`, and set `ASSISTANT_PROVIDER=ollama` in the ignored project `.env`. The default model and endpoint can be overridden by `LLM_OLLAMA_MODEL` and `LLM_OLLAMA_URL`. The endpoint is restricted to HTTP loopback. Keep downloaded models local and use a smaller downloaded model if memory or latency is inadequate. Run the project migrations and restart FastAPI after changes.

The optional `openai` mode uses `OPENAI_MODEL` and a restricted project key from `OPENAI_API_KEY` in the ignored environment. Keep the key out of chat, source control and browser code. Hosted planning sends the latest command and at most two short user-authored prior messages. Drafting can send explicit wording instructions. Retained assistant replies, stored meeting and mail contents, and Knowledge excerpts are kept on the local side. Requests use `store: false`. The provider's own data handling terms still apply. [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create) · [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses)

On this machine, the running Docker Ollama service reported zero GPU-resident bytes. The successful CPU smoke took 18.59 seconds for a workspace query and 55.56 seconds for a plan plus an email draft. This checkout uses a 90-second per-request timeout to accommodate that runner.

## Execution and monitoring

The graph validates a plan of up to three allowlisted steps, with reads before the final approval or write request. The backend runs each step as the current user in the active workspace and stops when a tool is blocked. A matching draft has one exact approval and remains subject to capability checks. A model cannot approve, send, grant access, or modify an approval. Local inference can draft a reply, summarize scoped meeting excerpts, or select authoritative RAG citations and completed briefing facts. Source IDs, permissions and execution receipts are assigned and verified by the backend. The original mock and extractive routes remain available.

Every model request reserves capacity before inference in PostgreSQL. Default limits are 30 requests per UTC day per provider, six per rolling minute, 150,000 estimated or reported tokens per UTC day, and 512 output tokens per call. Unknown outcomes retain their reservations for that day. The app reports actual provider token counts when returned and flags requests without reported usage. Capacity counters are shared across app workers and separate from the official provider billing limit. The current user sees their own model usage for the active workspace in **Assistant**. Audit & Activity records the model operation, status and request correlation without prompts, response payloads, credentials, or model reasoning.

Rate limits return a sanitized error and forward a valid retry delay. The user can retry a failed command from the composer. The app does not auto-retry model calls. Source-backed local presentation can fall back to deterministic excerpts when optional model enrichment fails. [OpenAI rate-limit guide](https://developers.openai.com/api/docs/guides/rate-limits)
