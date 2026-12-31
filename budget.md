# CEO Personal AI Agent — Finalized Student Development Strategy and Budget

## User

We will treat this as our finalized student development strategy.
Development: Localhost, free software, mock APIs and free real integrations.
Testing: Localhost with real APIs tested individually.
KTU S8 evaluation: Localhost with internet and real API integration.
Future production: Cloud deployment when required.

The only major limitation is that background processing cannot continue when your laptop is switched off. This is acceptable for the academic demonstration, but not for an eventual always-running production assistant.

No cloud deployment since this is for project work only. I am willing to build this project at lowest cost possible and show the live project working only at the time of project submission.

## Assistant

Understood. We will build the **CEO Personal AI Agent exclusively as a KTU S8 Main Project**, not as a commercial or production application.

Our priority is maximum functionality at minimum cost, with a fully working live demonstration during the external evaluation.

### 1. Finalized development strategy

| Stage | Environment | API usage |
|---|---|---|
| Development | Localhost | Mock APIs, local models and free APIs |
| Testing | Localhost | Mock testing and individual real API testing |
| External evaluation | Localhost + Internet | Real APIs and live functionality |
| Cloud deployment | Not required | Excluded from project scope |

**No cloud hosting, paid database hosting, domain registration or unnecessary subscriptions.**

### 2. Finalized technology stack

| Component | Technology | Cost |
|---|---|---:|
| Frontend | Next.js, React, TypeScript | ₹0 |
| UI design | Tailwind CSS, shadcn/ui | ₹0 |
| Backend | FastAPI, Python | ₹0 |
| LLM during development | Mock API / Ollama | ₹0 |
| LLM during evaluation | OpenAI API | Usage based |
| AI orchestration | LangGraph | ₹0 |
| RAG framework | LangChain | ₹0 |
| Embeddings | Local Sentence Transformers | ₹0 |
| Relational database | PostgreSQL | ₹0 |
| Vector database | Qdrant | ₹0 |
| Cache and queue | Valkey | ₹0 |
| Background processing | Celery | ₹0 |
| Workflow automation | n8n Community Edition | ₹0 |
| Speech recognition | faster-whisper | ₹0 |
| Audio processing | FFmpeg | ₹0 |
| Email verification | Mailpit | ₹0 |
| File storage | Local file system | ₹0 |
| Authentication | OAuth 2.0 / OpenID Connect | ₹0 |
| Email integration | Gmail API | ₹0 within quota |
| Calendar integration | Google Calendar API | ₹0 within quota |
| Document integration | Google Drive API | ₹0 within quota |
| Task integration | Google Tasks API | ₹0 within quota |
| Notifications | In-app notifications | ₹0 |
| Containerization | Docker Compose | ₹0 for eligible personal use |
| Hosting | Localhost | ₹0 |
| Version control | Git and GitHub | ₹0 |

### 3. Finalized architecture

```mermaid
flowchart TD
    U[CEO / Executive User<br/>Web browser · Voice and text commands]
    subgraph L[Localhost — Your laptop / Local development environment]
        F[Next.js Frontend<br/>Dashboard and user interaction]
        B[FastAPI Backend<br/>Authentication · Authorization · Business logic]
        F <--> B
        B <--> G[LangGraph — AI orchestration]
        B <--> N[n8n — Automation]
        B <--> P[PostgreSQL — Structured data]
        B <--> Q[Qdrant — Vector database]
        B <--> V[Valkey + Celery — Background jobs]
        B <--> W[Local Whisper — Transcription]
        B <--> S[Local Storage — Documents and audio]
        B <--> M[Mailpit — Email verification testing]
    end
    U <--> F
    B <-->|Internet connection| O[OpenAI API<br/>Real AI during testing and evaluation]
    B <-->|Internet connection| A[Google Workspace APIs<br/>Real productivity integrations]
```

All application components and databases will remain on your laptop. Only external API requests will require internet access.

### 4. Two operating modes

| Component | Development mode | Evaluation mode |
|---|---|---|
| LLM | Mock / local model | Real OpenAI API |
| Emails | Sample / test emails | Real Gmail |
| Calendar | Sample / test events | Real Google Calendar |
| Documents | Sample documents | Local + Google Drive |
| Tasks | Local tasks | Google Tasks integration |
| Speech recognition | Real local Whisper | Real local Whisper |
| Databases | Real local databases | Real local databases |
| Automation | Real local n8n | Real local n8n |
| Hosting | Localhost | Localhost |

**Proposed configuration — Development mode**

```env
APP_MODE=demo
LLM_PROVIDER=mock
EMAIL_PROVIDER=mock
CALENDAR_PROVIDER=mock
EMBEDDING_PROVIDER=local
```

**Proposed configuration — Evaluation mode**

```env
APP_MODE=live
LLM_PROVIDER=openai
EMAIL_PROVIDER=google
CALENDAR_PROVIDER=google
EMBEDDING_PROVIDER=local
```

These modes will be implemented in the actual application.

We will design the system so that switching between development and evaluation modes does not require modifying the source code.

### 5. Final project budget

**Development expenditure target: ₹0**

| Resource | Cost |
|---|---:|
| Software and frameworks | ₹0 |
| Database hosting | ₹0 |
| Application hosting | ₹0 |
| File storage | ₹0 |
| Domain registration | ₹0 |
| Workflow automation | ₹0 |
| Speech-to-text | ₹0 |
| Google API usage within quotas | ₹0 |
| Mock AI development | ₹0 |
| Real AI integration testing | ₹50–₹200* |
| Final live demonstration | ₹50–₹200* |

**Estimated total API consumption: ₹100–₹400**

Suggested credit reserve: ₹500–₹1,000, depending on minimum API credit purchase requirements and taxes.

*These are estimated usage budgets, not fixed charges. Existing laptop, electricity and internet expenses are excluded.*

### 6. Features we will NOT spend money on

- Cloud servers such as AWS, DigitalOcean or Azure.
- Managed PostgreSQL and Qdrant subscriptions.
- Paid n8n subscriptions.
- Commercial email verification services.
- Cloud object storage.
- Paid meeting-recording bots.
- Paid transcription APIs.
- Custom domains.
- Mobile application deployment.
- Production-grade scaling infrastructure.

### 7. Important evaluation preparation

Although we will primarily develop using mock and free services, **we should not test the real APIs for the first time in front of the external judges.**

We should complete at least one full live integration test before submission, covering Google account authorization, real email sending, calendar event creation and AI tool execution.

We will also prepare an explicitly labelled offline demonstration mode in case the college internet connection fails.

### 8. Final project principles

- Local-first development
- Free and open-source technologies wherever practical
- Real PostgreSQL and Qdrant databases
- Mock APIs during early development
- Free real APIs wherever available
- Paid AI APIs only when necessary
- Real working demonstration during external evaluation
- No cloud deployment
- No commercial or production requirements
- Preserve the original CEO Personal AI Agent features

The accepted limitations are that background processing stops when the laptop is switched off, local transcription depends on hardware performance, and live external APIs require internet connectivity. Automatic live remote meeting capture will be deferred; authorized audio uploads and meeting artifacts will be supported instead.

---

**Consider this our finalized development baseline for the KTU S8 Main Project.**

From now on, every technology selection and implementation decision should follow three priorities:

1. **Lowest possible cost.**
2. **Technical correctness and academic value.**
3. **A genuinely functional live project demonstration.**

We will not overengineer the application for commercial use. We will concentrate on completing the project, understanding its implementation and being able to confidently explain its architecture, algorithms, integrations and workflows during the project viva.

## Phase 9H expense and demo decision

Incremental API spending was **US$0**. All three verified Qwen3 4B inference calls ran on the existing local Ollama instance. Provider contract responses were simulated. The project owner deferred live Google data verification and kept Microsoft Graph live verification deferred. Local mock and connected walkthroughs remain available without a new paid service or cloud deployment.
