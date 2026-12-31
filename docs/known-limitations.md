# Phase 10 issue register and known limitations

| Severity | Finding | Status or mitigation |
|---|---|---|
| High | Real Google Workspace and Microsoft Graph acceptance still lacks account-authorized end-to-end email/calendar evidence. | Explicitly deferred by the project owner. Demonstrate fixture paths and label them. No actual provider write ran. |
| High | The locked PDF parser and settings library initially matched package advisories. | Patched pins and repeated parser, account and dependency verification. See [security review](security-review.md). |
| Medium | The mock agent missed exact demo phrasing and common speech splitting. | Added bounded briefing, preparation and reply phrases, and spoken scheduling hours. Arbitrary open-ended intent remains limited. |
| Medium | An injected source instruction could appear in an extractive meeting overview. | Exclude common instruction-like phrases from derived overviews and RAG evidence, while retaining the original authorized source. Backend capability checks remain the protection against tool execution. |
| Medium | A selected workflow detail waited for unrelated list requests and could overlap the next refresh. | Request list, notifications and detail together, with one round in flight. See the measured replay in the performance report. |
| Medium | Local-model fallback can still pick an unintended read tool for ambiguous or unsupported prompts. | Hybrid routing improved the development-set exact-plan score to 14/19. Use the verified demo commands and show denial and approval gates. |
| Medium | Google Tasks, Slack, Jira, CRM and remote meeting-platform operations are incomplete or unavailable. | Remain visible in the matrix. App data and in-app reminders work locally. |
| Medium | Human productivity effects, independent meeting annotation, multiple speakers and Indian English were not measured. | Report the controlled synthetic experiments separately. Use the included team protocol for a later human study. |
| Low | Connected reminders and pre-meeting scans group ticks into 15-minute windows. | Use manual rehearsal controls for immediate runs. Laptop shutdown pauses local schedules and background work. |
| Low | No external penetration test, container OS audit or production deployment was performed. | Run only on loopback with synthetic or dedicated authorized demo data. |

The project is locally demonstrable. The brief’s full submission gate includes genuinely authorized external operations and cannot be marked satisfied while those remain deferred.
