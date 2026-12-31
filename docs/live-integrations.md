# Localhost provider setup

Use dedicated demo accounts. Keep provider credentials in the ignored root `.env` file and use the same loopback hostname throughout the browser session. For the simplest Entra registration, use `http://localhost:3000` as `FRONTEND_ORIGIN` and open the app at that address. If the frontend runs on another port, register and use that exact callback URL. Use the backend migration and locked dependencies before enabling the adapters. The local password sign-in and mock productivity features remain available.

## Connection modes and scope

Use **Settings → Connected Applications** or the optional onboarding step. Mock exposes only fixture permissions and a synthetic address. Disconnected indicates the provider is configured and a grant is absent or unusable. Unavailable indicates missing local setup, an unsupported application, or unreadable credentials. A live grant appears only after the provider callback accepts authorization. The team maintains OAuth credentials in the ignored root `.env`. The app never requests external account passwords.

OAuth uses browser-bound, expiring state, S256 PKCE, fixed callback and return routes, and encrypted server-side token storage. Actual permissions and refresh changes are recorded. Successful inbox and calendar reads through **Integrations** update each application's synchronization time. Drive supports scoped read-only document retrieval. Google Tasks remains authorization preparation only. Slack, Jira, CRM and meeting-platform cards track pending project scope. [Google OAuth scopes](https://developers.google.com/identity/protocols/oauth2/scopes) · [Microsoft delegated consent](https://learn.microsoft.com/en-us/graph/auth-v2-user)

## Google OAuth, Gmail, Calendar and Drive

See [Google Workspace on localhost](google-workspace.md) for the console setup, application-specific scopes, exact callback origins, dedicated-account verification, disconnection, and provider-side revocation. Google identity sign-in and the individual Gmail, Calendar, and Drive grants are independent local features.

## Microsoft Graph

See [Microsoft Graph on localhost](microsoft-graph.md) for Entra setup, dedicated-account verification, scoped Outlook and Calendar operations, and revocation. Use the separate Connected Applications cards for new Microsoft grants. Previously authorized shared Microsoft Graph grants remain usable.

## Hosted Assistant

See [Assistant LLM on localhost](llm.md) for supported modes, safe hosted configuration, limited smoke testing, budget enforcement, and which conversation content is sent.

[OpenAI Responses API](https://developers.openai.com/api/docs/guides/migrate-to-responses) · [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses)

## Review and recovery

The live Integrations page is separate from mock Productivity. Proposals display the connected sender or calendar account and the exact payload before confirmation. A confirmed write is claimed durably before the provider call. Repeat decisions do not dispatch again. A timeout or interrupted dispatch leaves an unknown outcome. Verify the provider before creating another request. A failed or rejected version stays in history. Create a new proposal to change it.

Disconnect removes the local stored connection. Connected Applications can explicitly revoke Google consent at the provider. Google sign-in can be unlinked separately. Normal mock workflows do not automatically read or write connected providers.

## Phase 9E live verification pending

No registered demo clients or provider credentials were available for the implementation run. The contract and browser suites use synthetic provider responses. Phase 9F covers Google Workspace. Microsoft Graph live verification remains separately gated. OpenAI billable smoke testing requires separate approval and a restricted project key.
