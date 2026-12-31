# Development environment

Read-only inspection on 2026-12-11.

| Check | Observed |
|---|---|
| Repository | E:\Project 2 exists and was empty at the start. Git metadata and the reference documents were absent at initial inspection. The PDFs and budget were subsequently located at the root. |
| Windows | Build 26300. OS edition via CIM was inaccessible. |
| CPU, RAM | AMD Ryzen 5 5600X, 12 logical processors, approximately 15.9 GiB usable physical RAM |
| GPU | NVIDIA GeForce RTX 3050, 8192 MiB VRAM, driver 621.47 from nvidia-smi |
| Disk | Approximately 84.4 GiB free on C: and 103.8 GiB free on E: |
| Git | 2.56.1.windows.1 |
| Node/npm | Node 26.14.0 and npm 11.21.3 |
| Python | 3.15.2 only, as listed by the Python launcher |
| Docker | CLI 29.10.1 and Compose v5.8.1. Docker Desktop Linux engine pipe did not respond. |
| WSL | Executable present. This session received access denied, so WSL2 state and virtualization remain unverified. |
| Optional utilities | Ollama, ffmpeg and pdftotext were not found on PATH. A bundled pdftoppm executable was visible. |

## Setup for approved implementation

1. Verify WSL2 and Docker Desktop from an ordinary interactive Windows session using `wsl --status`, `docker info` and `docker compose version`. Install/update only what is missing. Confirm the Linux engine is accessible before testing Compose.
2. Use Node 24 LTS as the proposed common frontend baseline and Python 3.12 in an isolated virtual environment as the proposed backend baseline. The official Next.js page lists Node 20.9 as its minimum. Verify stable dependency pins and installability, including Windows wheels, before locking versions. [Node release schedule](https://nodejs.org/en/about/previous-releases), [Next.js setup](https://nextjs.org/docs/app/getting-started/installation), [Docker Desktop on Windows](https://docs.docker.com/desktop/setup/install/windows-install/).
3. Use Git locally. Set up GitHub collaboration only with authorization. Install Playwright Chromium at the first browser test milestone. Pytest/backend lint and ESLint join the project dependency lockfiles.
4. At the voice and knowledge milestones, install the corresponding optional ML groups and cache weights. Faster-whisper uses PyAV for decoding, so add system FFmpeg only if the chosen audio path requires it. Benchmark CPU INT8 first. Install Ollama only if the team elects to test a local LLM. [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Sentence Transformers](https://sbert.net/docs/installation.html).

Inspection commands included `Get-ChildItem`, `Test-Path`, `rg --files`, `Get-Command`, runtime version commands, `py -0p`, `docker info`, `wsl --status` and `nvidia-smi`. No installers or service startups were run in Phase 0.

Phase 0 source review located the academic PDFs and budget file at the project root after the initial environment scan. Bundled pypdf and Poppler rendered and extracted the sources. Docker engine access and WSL2 configuration remain unverified from the earlier scan. Phase 1 should verify them from the normal app/terminal context before the Compose checks.

## Phase 1 runtime

The tested backend environment uses bundled Python 3.12.16 in a repository-local virtual environment. The installed system Node is 26.14.0. Node 24 LTS is the team baseline. Docker Desktop 4.102.0 was open, and the shell's access to the Linux engine named pipe was denied even after waking the engine from Resource Saver mode. The team started the project in regular Windows PowerShell. The three containers were then verified in Docker Desktop and via their published localhost endpoints from the shell with the network grant. Git was initialized locally after access to the metadata directory was granted.
