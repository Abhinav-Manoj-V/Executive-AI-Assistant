# Academic review

Reviewed the one-page abstract, the 50-page report, and the development strategy on 2026-12-11. The source files are stored at the project root: [abstract](../ceo.pdf), [detailed report](../singleteam3zip.pdf), and [budget strategy](../budget.md). Extracted report text with pypdf and rendered the diagram pages with Poppler for visual inspection. Page numbers below refer to the printed report. Viewer pages are one-based.

## Source and figure locator

| Evidence | Printed pages | Viewer pages | Review finding |
|---|---|---|---|
| Abstract and report abstract | Abstract p. 1 and report p. iii | 1 and 5 in their respective files | Voice/text, productivity tools, meeting intelligence, organizational RAG and pre-meeting briefing are core. The agreed stack and Google Workspace/Microsoft Graph appear in both. |
| Chapter 3 | 10–18 | 18–26 | Auth/workspace, voice, contextual processing, supported integrations, meeting intelligence, workflows and structured/semantic storage. Privacy and external access feasibility are explicit. |
| Fig. 4.1, architecture | 20 | 28 | User → Next.js → auth/security → FastAPI → Whisper for audio → LangGraph and GPT-based LLM. RAG and n8n branch from orchestration. Integration includes Google Workspace, Graph and meeting services. The output returns to the frontend. |
| Fig. 4.2, use cases | 23 | 31 | Executive, guide/administrator and enterprise systems are distinct actors. The roles and use cases are traced below. |
| Fig. 4.3, DFD Level 0 | 26 | 34 | Executive supplies a request and receives a response. The system exchanges data with enterprise services and the database. The guide supplies policy/access configuration and receives an audit trail report. |
| Fig. 4.4, DFD Level 1 | 27 | 35 | Eight processes connect the actors, an identity provider, enterprise APIs and five data stores. User scope travels with the RAG query. Approval prompts return in the response. |
| Fig. 4.5, DFD Level 2 | 30 | 38 | Identity verification, scope filters, policy/approval gating, retry/refresh, job state, notifications and separate audit write/read paths are visible. |
| Fig. 4.6, ER diagram | 33 | 41 | All 16 entities are carried into database-design.md. The source marks one-to-many records and a task/action-item one-to-one link. |
| Fig. 4.7, Gantt | 35 | 43 | Eleven weeks cover topic selection through report generation. The implementation milestones in development-plan.md start after this academic design work. |
| §4.6, module division | 36–39 | 44–47 | Five named modules correspond to the five functional areas in the master prompt. The team has four owners with the last owner covering infrastructure, automation and live connectors across modules. |

## Use case and actor trace

| Actor | Use cases from Fig. 4.2 / §4.2 | Requirements |
|---|---|---|
| Executive | Authenticate through OAuth 2.0/SSO, use voice or chat, receive an AI response, view daily briefing | SEC-01, SEC-05, AI-01, VO-01, WF-01 |
| Executive | Configure meeting privacy, record/transcribe, summarize and extract actions | MT-01, MT-02, MT-03 |
| Executive | Retrieve authorized organizational knowledge, track follow-ups and approve sensitive actions | KB-01, KB-02, TK-01, WF-03, WF-04, SEC-03 |
| Guide/administrator | Configure access and confidentiality policy and review audit trail | SEC-04 |
| External systems | Provide authorized service data and operation results used in responses | INT-01, INT-02, INT-03, INT-04 |

The figure uses dashed arrows for related use cases without explicit UML relationship stereotypes. Implement the executive approval as a separate authenticated decision. Use privacy enforcement on recording, transcription, summary and knowledge retrieval. Route external results through backend authorization, validation and response composition.

## DFD decomposition and reconciliation

| Level 1 process | Level 2 substeps shown | Stores/flows |
|---|---|---|
| 1.0 Authenticate & authorize | 1.1 login, 1.2 identity verification, 1.3 permission checks | External identity provider, D1 and access events to audit |
| 2.0 Interpret & orchestrate | 2.1 voice transcription, 2.2 intent and plan, 2.3 authorized query | Authorized requests, transcript, query, permissions and tool needs |
| 3.0 Retrieve knowledge | 3.1 user-scoped search, 3.2 tool coordination and answer composition | D4 matching chunks, context and composed result |
| 4.0 Execute actions & integrations | 4.1 policy/approval, 4.2 integration retry/refresh, 4.3 task/reminder/status update | Approved request, external result and errors, D2 and audit events |
| 5.0 Process meetings | 5.1 audio transcription, 5.2 summary/actions/briefing | D3 transcript, D2 pending actions and result to orchestration |
| 6.0 Index knowledge | 6.1 extract/chunk, 6.2 embed | D3 and permitted provider content to D4 |
| 7.0 Generate response & status | 7.1 format, 7.2 pending/done/failed, 7.3 display/notify | Draft, result, approval prompt, status and notification to executive |
| 8.0 Manage policy & audit | 8.1 configure policy, 8.2 write events, 8.3 generate audit report | Guide/admin, D1 and D5 |

Level 0 groups database access into one symbol, while Levels 1 and 2 divide it into D1 users/policies, D2 tasks/workflows, D3 documents/transcripts, D4 vector index and D5 audit. The identity provider drawn at Levels 1 and 2 is a separate runtime boundary, even though Level 0 groups external services. Fig. 4.5 shows a voice branch but no explicit direct text connector into intent planning. §3.2 requires both, so text enters intent processing directly. Fig. 4.4 shows indexing of provider content with no intervening permission step. Reuse the intake and retrieval authorization guard for approved connector sources. Fig. 4.5 shows an approval request and an approved downstream edge. Implement the executive's response as a persisted decision with rejection and versioning, as specified in the brief.

## Module ownership

| Report module | Planned phase(s) | Lead |
|---|---|---|
| §4.6.1 Interface and voice | 2–3, 5 | Member 1, with Member 3 for transcription |
| §4.6.2 AI and context | 3, 9 | Member 3, with Member 2 for execution policy |
| §4.6.3 Email, calendar and tasks | 4, 9 | Member 2, with Member 4 for providers |
| §4.6.4 Meetings and knowledge | 6–7 | Member 3 |
| §4.6.5 Automation | 8 | Member 4 |

Phase 9A extends the §3.1 account and workspace flows with self-registration. Figure 4.2 assigns confidentiality policy and audit review to the guide/administrator. Self-registration grants an Executive membership and workspace ownership. Figure 4.5 places authorization and audit recording in separate backend steps. See [requirements](requirements.md) for acceptance evidence, [database design](database-design.md) for ER mapping and [decisions](decisions.md) for issues to approve.
