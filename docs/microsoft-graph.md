# Microsoft Graph on localhost

Use a dedicated Microsoft demo mailbox with both Outlook email and a calendar. A personal Outlook.com demo mailbox is suitable for the app’s delegated operations. A work or school demo mailbox also works when it has Exchange Online and the tenant permits consent. App registration requires access to a Microsoft Entra directory that allows app registrations. If you cannot register an app, ask the directory administrator for a development registration. Keep testing local and use an existing eligible account rather than buying a subscription. [Register an app in Microsoft Entra](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app) · [Calendar endpoints and accounts](https://learn.microsoft.com/en-us/graph/api/user-list-calendarview?view=graph-rest-1.0)

## 1. Register the application

1. Open the [Microsoft Entra admin center](https://entra.microsoft.com), select the demo directory and go to **Entra ID → App registrations → New registration**.
2. Name the app **Executive AI Assistant Local Demo**. For a personal Outlook.com demo mailbox select **Accounts in any organizational directory and personal Microsoft accounts**. For a demo mailbox in your own work or school directory, **Accounts in this organizational directory only** is sufficient.
3. Select **Web** and register `http://localhost:3000/api/integrations/microsoft/callback`. The callback is HTTP only for localhost development. Keep implicit grant disabled. The backend handles the confidential authorization code exchange with S256 PKCE.
4. On **Overview**, copy the **Application (client) ID**. If using single-tenant registration, copy the **Directory (tenant) ID** as well. Under **Certificates & secrets → Client secrets → New client secret**, create a short-lived development secret and copy its **Value** once. Keep the value out of chat, source control and screenshots.

Microsoft’s web redirect form may refuse HTTP with `127.0.0.1`. To keep Project 2’s current IP-based origin, open the registered app’s **Manifest** in Entra, append `http://127.0.0.1:3000/api/integrations/microsoft/callback` to `web.redirectUris`, and save. If Entra declines the manifest change, use the `localhost` Web callback from step 3. With the localhost option in step 3, add the corresponding localhost Google callback to the existing Google OAuth client if you also want to start new Google OAuth connections using that browser origin. Leave the existing Google callback registered. [Redirect URI rules and loopback configuration](https://learn.microsoft.com/en-us/entra/identity-platform/reply-url#localhost-exceptions) · [Current manifest field names](https://learn.microsoft.com/en-us/entra/identity-platform/azure-active-directory-graph-app-manifest-deprecation) · [Authorization code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow)

## 2. Add delegated Microsoft Graph permissions

Under **API permissions → Add a permission → Microsoft Graph → Delegated permissions**, add `User.Read`, `Mail.Read`, `Mail.Send`, and `Calendars.ReadWrite`. The OAuth request also includes `offline_access` for token refresh. Outlook requests only its two mail scopes and account identity. Microsoft Calendar requests only its calendar scope and account identity. The planned Outlook read and reply operations use message content, and calendar writes require the write scope. Tenant policy can require administrator consent. Use only a tenant you are authorized to configure. [Delegated consent](https://learn.microsoft.com/en-us/graph/auth-v2-user) · [Graph permissions reference](https://learn.microsoft.com/en-us/graph/permissions-reference)

## 3. Configure Project 2

Set these keys in the ignored root `E:\Project 2\.env`, replacing the example values locally.

```dotenv
MICROSOFT_CLIENT_ID=<application-client-id>
MICROSOFT_CLIENT_SECRET=<client-secret-value>
MICROSOFT_TENANT=consumers
FRONTEND_ORIGIN=http://localhost:3000
```

Use `consumers` for personal demo accounts, the directory ID for a single-tenant work or school app, and `common` only when the registration accepts both audiences. If you registered the IP-based redirect, leave `FRONTEND_ORIGIN=http://127.0.0.1:3000`. Keep the existing `INTEGRATION_TOKEN_KEY` because it protects the previously stored Google and Microsoft grants. For a clean installation with no saved connections, generate a Fernet key locally with `.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` from the backend folder and set it in the ignored file.

Restart FastAPI after editing the environment. Use the [README startup commands](../README.md) and open the hostname matching your chosen callback. Sign into your Executive AI Assistant account and open **Settings → Connected Applications** (or use the onboarding step). Connect **Microsoft Outlook** and **Microsoft Calendar** separately. Complete consent only on Microsoft’s site using the dedicated mailbox. Provider account connection and application login use separate sessions.

## 4. Verify with the demo mailbox

1. Confirm both cards say **Live connection**, show the demo address, and list their granted permissions. Open **Microsoft Outlook** and check inbox, search, conversation and reply draft. A conversation shows up to 25 messages. Drafts stay in the application until a send is separately approved.
2. Review the Outlook draft in **Approval Centre** before deciding whether to send it to the agreed demo recipient. Confirm that the application records acceptance and check Sent Items and the recipient mailbox for delivery. Graph’s response confirms acceptance only. [Send mail](https://learn.microsoft.com/en-us/graph/api/user-sendmail?view=graph-rest-1.0) · [Reply to a message](https://learn.microsoft.com/en-us/graph/api/message-reply?view=graph-rest-1.0)
3. Open **Microsoft Calendar**, load upcoming events, and check a free time and a conflicting time. The check covers the connected account’s primary calendar. Approve a demo event, then separately approve a change and cancellation. Verify results in Outlook Calendar and Audit & Activity. [Calendar view](https://learn.microsoft.com/en-us/graph/api/user-list-calendarview?view=graph-rest-1.0)
4. Disconnect each card to remove its stored local grant. To remove consent on Microsoft’s side for a work or school account, use **My Apps → Manage your application → Revoke Permissions** or contact the tenant administrator for consent they granted. For a personal account, review app access through [Microsoft account consent management](https://account.live.com/consent/Manage). Provider-side revocation applies to the app and can require reconnecting both cards. [Microsoft My Apps revocation](https://support.microsoft.com/en-us/accounts-billing/work-school/edit-or-revoke-application-permissions-in-the-my-apps-portal)

If Microsoft reports `AADSTS50011`, check the app type, the browser hostname, `FRONTEND_ORIGIN`, and the registered path. If consent requests administrator approval or Outlook reports a missing mailbox, stop the live test and use an authorized demo directory and mailbox or keep the mock provider. Record each operation as completed, denied, failed, or pending using the actual outcome.
