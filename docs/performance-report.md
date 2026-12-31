# Phase 10 performance and resource report

Observed on the Windows 11 development host with AMD Ryzen 5 5600X, GeForce RTX 3050 8 GiB, Python 3.12.16, 12 logical processors and 17.10 GB addressable physical RAM (decimal). Model, regression and evaluation activity shared this host. Values are local benchmark observations with the workflow and services already provisioned where specified.

| Measurement | n | Median or single observation | p95 |
|---|---:|---:|---:|
| FastAPI, Next.js and worker restart, Compose dependencies ready | 1 | 14.58 s | — |
| FastAPI in-process setup | 1 | 368.90 ms | — |
| Login HTML on a warm connection | 11 | 3.48 ms | 4.33 ms |
| Desktop Chromium login heading ready | 7 | 58.62 ms | 218.33 ms |
| Mobile Chromium login heading ready | 7 | 36.98 ms | 41.11 ms |
| FastAPI readiness HTTP | 11 | 6.81 ms | 7.77 ms |
| Signed-in dashboard API | 12 | 51.11 ms | 79.88 ms |
| RAG search API | 7 | 185.31 ms | 398.29 ms |
| MiniLM/Qdrant indexing, first batch | 1 | 3.174 s | — |
| MiniLM/Qdrant indexing, following batch | 1 | 223.34 ms | — |
| PostgreSQL indexed lookup, execution plan | 1 | 0.334 ms | — |
| Whisper, following the initial model load | 5 | 1.439 s | 1.567 s |
| Direct Ollama intent requests, including timeout | 19 | 22.20 s | 65.11 s |
| Hybrid intent routing | 19 | 0.11 ms | 14.30 s |
| Live signed-in pending draft through local Ollama | 1 | 30.29 s | — |
| Four workflow runs and reviewed follow-up preparation from the prepared rehearsal | 1 | 34.43 s | — |

## Measured change

A single selected-workflow poll requests history, alerts and detail in parallel. The captured replay alternated both versions over the same three authorized endpoints. Twelve sequential rounds yielded **88.81 ms median / 108.34 ms p95**. Twelve concurrent rounds yielded **49.12 ms median / 124.91 ms p95**. The median improved about **44.7%**. The short-run tail worsened by **16.57 ms**. One poll stays in flight at a time.

The HTTP sampling window measured **49.56%** whole-host CPU activity and about **15.0 GB** used RAM. This is a whole-host snapshot, not an isolated application footprint. Cached Whisper files occupied **147.9 MB**, MiniLM **90.9 MB**, and the measured Next.js output directory **102.3 MB**. Docker engine cold-start latency and individual container resource use were not instrumented.

The raw direct Ollama plan run reported 3,697 input and 741 output tokens on responses with usage. Model calls used the local endpoint. Phase 10 paid API spending was zero. The first speech sample includes model loading and is listed separately in the [speech CSV](../evaluation/results/speech.csv).

[HTTP timings](../evaluation/results/http-timing.csv) · [Rendered login timings](../evaluation/results/page-timing.csv) · [API measurements](../evaluation/results/performance.csv) · [Poll replay](../evaluation/results/workflow-poll-timing.csv) · [Resources](../evaluation/results/resources.json) · [Restart](../evaluation/results/restart.json)
