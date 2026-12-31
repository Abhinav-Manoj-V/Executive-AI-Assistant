from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from urllib.parse import quote, urlencode
from uuid import UUID

import httpx
from fastapi import HTTPException

from app.google_workspace import gmail_list, google_calendar_busy, reply_target
from app.integration_schemas import ChangeEvent, EmailWrite, RemoveEvent
from app.settings import Settings

GOOGLE = "https://www.googleapis.com"
GRAPH = "https://graph.microsoft.com/v1.0"
GOOGLE_IDENTITY = ("openid", "email")
GRAPH_MAIL_FIELDS = "id,conversationId,subject,from,bodyPreview"
GMAIL = (GOOGLE + "/auth/gmail.readonly", GOOGLE + "/auth/gmail.send")
CALENDAR = GOOGLE + "/auth/calendar.events.owned"
DRIVE_READ = GOOGLE + "/auth/drive.readonly"
GRAPH_SCOPES = ("User.Read", "Mail.Read", "Mail.Send", "Calendars.ReadWrite")


class ProviderError(HTTPException):
    def __init__(self, status_code, detail, *, uncertain=False, provider_status=None):
        super().__init__(status_code, detail)
        self.uncertain = uncertain
        self.provider_status = provider_status


def utc(value):
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class Providers:
    def __init__(self, settings: Settings, transport=None):
        self.settings = settings
        self.transport = transport

    def configured(self, provider):
        return bool(all(self.credentials(provider)))

    def credentials(self, provider):
        s = self.settings
        if provider == "google":
            return s.google_client_id, s.google_client_secret
        return s.microsoft_client_id, s.microsoft_client_secret

    def identity_url(self, provider, token=False):
        if provider == "google":
            return (
                "https://oauth2.googleapis.com/token"
                if token
                else "https://accounts.google.com/o/oauth2/v2/auth"
            )
        endpoint = "token" if token else "authorize"
        return f"https://login.microsoftonline.com/{self.settings.microsoft_tenant}/oauth2/v2.0/{endpoint}"

    def redirect(self, provider):
        return self.settings.frontend_origin + f"/api/integrations/{provider}/callback"

    def scopes(self, provider, purpose):
        if provider == "google":
            if purpose == "signup":
                return (*GOOGLE_IDENTITY, "profile")
            return GOOGLE_IDENTITY + (*GMAIL, CALENDAR) if purpose == "connect" else GOOGLE_IDENTITY
        return ("offline_access", *GRAPH_SCOPES)

    def authorize(self, provider, purpose, state, challenge, *, scopes=None):
        client_id, _ = self.credentials(provider)
        params = {
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": self.redirect(provider),
            "scope": " ".join(scopes or self.scopes(provider, purpose)),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if provider == "google" and purpose in {"connect", "application"}:
            params.update(access_type="offline", prompt="consent select_account")
        if provider == "microsoft":
            params.update(response_mode="query", prompt="select_account")
        return self.identity_url(provider) + "?" + urlencode(params)

    def call(
        self, method, url, *, token=None, write=False, headers=None, allow_empty=False, **kwargs
    ):
        request_headers = dict(headers or {})
        if token:
            request_headers["Authorization"] = f"Bearer {token}"
        try:
            with httpx.Client(transport=self.transport, timeout=8, trust_env=False) as client:
                response = client.request(method, url, headers=request_headers, **kwargs)
        except httpx.RequestError as exc:
            raise ProviderError(
                503, "The external provider could not be reached.", uncertain=write
            ) from exc
        self.check_status(response, write=write)
        if response.status_code in {202, 204} or allow_empty and not response.content:
            return {}, response.headers
        try:
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError()
            return data, response.headers
        except ValueError as exc:
            raise ProviderError(
                502, "The provider returned an invalid response.", uncertain=write
            ) from exc

    @staticmethod
    def check_status(response, *, write=False):
        if response.is_error or response.is_redirect:
            status = response.status_code
            if status == 412:
                raise ProviderError(409, "The calendar event changed. Review its latest version.")
            if status == 429:
                raise ProviderError(429, "The provider rate limit was reached. Try again later.")
            if status in {400, 401, 403, 404, 409}:
                raise ProviderError(
                    409,
                    "The provider declined the request. Check access and the latest record.",
                    provider_status=status,
                )
            raise ProviderError(503, "The provider returned an unexpected result.", uncertain=write)

    def fetch_bytes(self, url, token, params, limit):
        try:
            with httpx.Client(transport=self.transport, timeout=12, trust_env=False) as client:
                with client.stream(
                    "GET", url, params=params, headers={"Authorization": f"Bearer {token}"}
                ) as response:
                    self.check_status(response)
                    size = response.headers.get("content-length", "")
                    if size.isdecimal() and int(size) > limit:
                        raise HTTPException(
                            413, "The Drive file exceeds the 8 MiB retrieval limit."
                        )
                    content = bytearray()
                    for segment in response.iter_bytes():
                        if len(content) + len(segment) > limit:
                            raise HTTPException(
                                413, "The Drive file exceeds the 8 MiB retrieval limit."
                            )
                        content.extend(segment)
                    return bytes(content)
        except httpx.RequestError as exc:
            raise ProviderError(503, "Could not retrieve the Drive file.") from exc

    def revoke_google(self, token):
        self.call(
            "POST", "https://oauth2.googleapis.com/revoke", data={"token": token}, allow_empty=True
        )

    def exchange(self, provider, *, code=None, verifier=None, refresh=None):
        client_id, secret = self.credentials(provider)
        if not client_id or not secret:
            raise ProviderError(503, "Configure this provider first.")
        secret = secret.get_secret_value()
        form = {"client_id": client_id, "client_secret": secret}
        if refresh:
            form.update(grant_type="refresh_token", refresh_token=refresh)
        else:
            form.update(
                grant_type="authorization_code",
                code=code,
                code_verifier=verifier,
                redirect_uri=self.redirect(provider),
            )
        data, _ = self.call("POST", self.identity_url(provider, token=True), data=form)
        try:
            if not isinstance(data["access_token"], str) or not data["access_token"]:
                raise ValueError()
            if data.get("token_type", "").casefold() != "bearer":
                raise ValueError()
            data["expires_in"] = int(data["expires_in"])
            if not 1 <= data["expires_in"] <= 86400:
                raise ValueError()
            return data
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise ProviderError(502, "The provider returned an invalid token response.") from exc

    def profile(self, provider, access, *, include_name=False):
        if provider == "google":
            data, _ = self.call(
                "GET", "https://openidconnect.googleapis.com/v1/userinfo", token=access
            )
            subject, label = data.get("sub"), data.get("email")
            if data.get("email_verified") is not True:
                raise ProviderError(403, "Google has not verified this email.")
        else:
            data, _ = self.call(
                "GET", GRAPH + "/me", token=access, params={"$select": "id,mail,userPrincipalName"}
            )
            subject, label = data.get("id"), data.get("mail") or data.get("userPrincipalName")
        if (
            not isinstance(subject, str)
            or not 1 <= len(subject) <= 255
            or not isinstance(label, str)
            or not 1 <= len(label) <= 254
        ):
            raise ProviderError(502, "The provider returned an incomplete identity.")
        if include_name:
            name = data.get("name")
            return subject, label, name if isinstance(name, str) else ""
        return subject, label

    def inbox(self, provider, access, query=None):
        if provider == "microsoft":
            path = "/me/mailFolders/inbox/messages"
            params = {"$top": 8, "$select": GRAPH_MAIL_FIELDS}
            if query:
                path = "/me/messages"
                params["$search"] = '"' + query.replace("\\", "\\\\").replace('"', '\\"') + '"'
            else:
                params["$orderby"] = "receivedDateTime desc"
            data, _ = self.call("GET", GRAPH + path, token=access, params=params)
            return [graph_message(row) for row in data["value"][:8]]
        return gmail_list(self.call, access, query)

    def outlook_thread(self, access, key):
        escaped_key = key.replace("'", "''")
        data, _ = self.call(
            "GET",
            GRAPH + "/me/messages",
            token=access,
            params={
                "$filter": f"conversationId eq '{escaped_key}'",
                "$select": GRAPH_MAIL_FIELDS + ",body",
                "$top": 25,
            },
            headers={"Prefer": 'outlook.body-content-type="text"'},
        )
        messages = []
        for row in data["value"][:25]:
            if row.get("conversationId") != key:
                continue
            body = row.get("body") or {}
            content = body.get("content") if body.get("contentType", "").lower() == "text" else None
            messages.append(
                {**graph_message(row), "body": (content or row.get("bodyPreview") or "")[:12000]}
            )
        if not messages:
            raise ProviderError(404, "The Outlook conversation is unavailable.")
        return {"id": key, "messages": messages}

    def outlook_reply_target(self, access, key, message):
        data, _ = self.call(
            "GET",
            GRAPH + "/me/messages/" + quote(message, safe=""),
            token=access,
            params={"$select": "id,conversationId,subject,from,replyTo"},
        )
        sender = graph_address(data.get("from"))
        recipients = [graph_address(row) for row in (data.get("replyTo") or [])] or [sender]
        subject = data.get("subject") or "(No subject)"
        subject = subject if subject.lower().startswith("re:") else "Re: " + subject
        if (
            data.get("id") != message
            or data.get("conversationId") != key
            or len(recipients) != 1
            or not recipients[0]
            or any(char in subject for char in "\r\n")
        ):
            raise ProviderError(409, "This Outlook message has no single supported reply target.")
        return recipients[0], subject

    def calendar_busy(self, provider, access, starts_at, ends_at, *, exclude=None):
        if provider == "google":
            return google_calendar_busy(self.call, access, starts_at, ends_at, exclude=exclude)
        url = GRAPH + "/me/calendar/calendarView"
        params = {
            "startDateTime": utc(starts_at),
            "endDateTime": utc(ends_at),
            "$select": "id,start,end,showAs,isCancelled,responseStatus",
            "$top": 100,
        }
        busy = []
        for _ in range(3):
            data, _ = self.call(
                "GET",
                url,
                token=access,
                params=params,
                headers={"Prefer": 'outlook.timezone="UTC"'},
            )
            for row in data["value"]:
                if (
                    row["id"] == exclude
                    or row.get("isCancelled")
                    or row.get("showAs") == "free"
                    or (row.get("responseStatus") or {}).get("response") == "declined"
                ):
                    continue
                start = datetime.fromisoformat(graph_time(row["start"]["dateTime"]))
                end = datetime.fromisoformat(graph_time(row["end"]["dateTime"]))
                if start < ends_at and end > starts_at:
                    busy.append({"starts_at": utc(start), "ends_at": utc(end)})
            next_page = data.get("@odata.nextLink")
            if not next_page or busy:
                return busy
            parsed = httpx.URL(next_page)
            if (
                parsed.scheme != "https"
                or parsed.netloc != b"graph.microsoft.com"
                or parsed.userinfo
                or parsed.path != "/v1.0/me/calendar/calendarView"
            ):
                raise ProviderError(502, "Microsoft Graph returned an invalid calendar page.")
            url, params = next_page, None
        raise ProviderError(
            409, "The calendar interval is too busy to verify. Choose a shorter interval."
        )

    def calendar(self, provider, access, now):
        return self.calendar_window(provider, access, now, now + timedelta(days=30))

    def calendar_window(self, provider, access, start, ends_at):
        end = utc(ends_at)
        if provider == "google":
            url = GOOGLE + "/calendar/v3/calendars/primary/events"
            data, _ = self.call(
                "GET",
                url,
                token=access,
                params={
                    "timeMin": utc(start),
                    "timeMax": end,
                    "singleEvents": "true",
                    "orderBy": "startTime",
                    "maxResults": 25,
                },
            )
            return [
                {
                    "id": row["id"],
                    "revision": row.get("etag"),
                    "title": row.get("summary") or "(Untitled)",
                    "starts_at": row["start"].get("dateTime") or row["start"].get("date"),
                    "ends_at": row["end"].get("dateTime") or row["end"].get("date"),
                    "attendees": [
                        item["email"] for item in row.get("attendees", []) if item.get("email")
                    ],
                    "all_day": "date" in row["start"],
                    "timezone": row["start"].get("timeZone"),
                    "editable": row.get("organizer", {}).get("self") is True,
                }
                for row in data.get("items", [])
                if row.get("status") != "cancelled" and row.get("start") and row.get("end")
            ]
        data, _ = self.call(
            "GET",
            GRAPH + "/me/calendar/calendarView",
            token=access,
            params={
                "startDateTime": utc(start),
                "endDateTime": end,
                "$top": 25,
                "$orderby": "start/dateTime",
            },
            headers={"Prefer": 'outlook.timezone="UTC"'},
        )
        return [
            {
                "id": row["id"],
                "revision": row.get("@odata.etag"),
                "title": row.get("subject") or "(Untitled)",
                "starts_at": graph_time(row["start"]["dateTime"]),
                "ends_at": graph_time(row["end"]["dateTime"]),
                "attendees": [
                    item["emailAddress"]["address"]
                    for item in row.get("attendees", [])
                    if item.get("emailAddress", {}).get("address")
                ],
                "all_day": row.get("isAllDay", False),
                "editable": row.get("isOrganizer") is True,
            }
            for row in data.get("value", [])
            if not row.get("isCancelled")
        ]

    def send(self, provider, access, action: EmailWrite, approval_id: UUID):
        if provider == "google":
            mail = EmailMessage()
            mail["To"], mail["Subject"] = action.recipient, action.subject
            mail["Message-ID"] = f"<{approval_id.hex}@executive-assistant.local>"
            if action.thread_id:
                sender, subject, parent, references = reply_target(
                    self.call, access, action.thread_id, action.reply_message_id
                )
                if sender.casefold() != action.recipient.casefold() or subject != action.subject:
                    raise ProviderError(409, "The reviewed reply no longer matches the thread.")
                mail["In-Reply-To"], mail["References"] = parent, references
            mail.set_content(action.body)
            payload = {"raw": urlsafe_b64encode(mail.as_bytes()).decode()}
            if action.thread_id:
                payload["threadId"] = action.thread_id
            data, _ = self.call(
                "POST",
                GOOGLE + "/gmail/v1/users/me/messages/send",
                token=access,
                json=payload,
                write=True,
            )
            key = data.get("id")
            if not isinstance(key, str) or not key:
                raise ProviderError(
                    502, "Gmail did not confirm the sent message ID.", uncertain=True
                )
            return "Gmail accepted the message. ID: " + key
        if action.thread_id:
            recipient, subject = self.outlook_reply_target(
                access, action.thread_id, action.reply_message_id
            )
            if recipient.casefold() != action.recipient.casefold() or subject != action.subject:
                raise ProviderError(409, "The reviewed reply no longer matches the conversation.")
            self.call(
                "POST",
                GRAPH + "/me/messages/" + quote(action.reply_message_id, safe="") + "/reply",
                token=access,
                write=True,
                json={"message": {"body": {"contentType": "Text", "content": action.body}}},
            )
            return "Microsoft Graph accepted the reply request."
        self.call(
            "POST",
            GRAPH + "/me/sendMail",
            token=access,
            write=True,
            json={
                "message": {
                    "subject": action.subject,
                    "body": {"contentType": "Text", "content": action.body},
                    "toRecipients": [{"emailAddress": {"address": action.recipient}}],
                },
                "saveToSentItems": True,
            },
        )
        return "Microsoft Graph accepted the send request."

    def event_write(self, provider, access, action, approval_id):
        is_google = provider == "google"
        url = (
            GOOGLE + "/calendar/v3/calendars/primary/events" if is_google else GRAPH + "/me/events"
        )
        headers, params = {}, {}
        if isinstance(action, ChangeEvent | RemoveEvent):
            url += "/" + quote(action.event_id, safe="")
            current, response_headers = self.call("GET", url, token=access)
            tag = current.get("etag" if is_google else "@odata.etag") or response_headers.get(
                "etag"
            )
            organizer = (
                current.get("organizer", {}).get("self") is True
                if is_google
                else current.get("isOrganizer") is True
            )
            if tag != action.revision or not organizer:
                raise ProviderError(409, "The event changed or you are not the organizer.")
            headers["If-Match"] = action.revision
        if isinstance(action, RemoveEvent):
            if is_google:
                params["sendUpdates"] = "all"
            self.call("DELETE", url, token=access, write=True, headers=headers, params=params)
            return "Provider accepted the calendar cancellation."
        busy = self.calendar_busy(
            provider,
            access,
            action.starts_at,
            action.ends_at,
            exclude=getattr(action, "event_id", None),
        )
        if busy:
            raise ProviderError(409, "The requested time overlaps a busy calendar event.")
        if is_google:
            body = {
                "summary": action.title,
                "start": {"dateTime": utc(action.starts_at)},
                "end": {"dateTime": utc(action.ends_at)},
                "attendees": [{"email": a} for a in action.attendees],
            }
            params["sendUpdates"] = (
                "all" if action.attendees or isinstance(action, ChangeEvent) else "none"
            )
            if not isinstance(action, ChangeEvent):
                body["id"] = approval_id.hex
        else:
            body = {
                "subject": action.title,
                "start": {"dateTime": utc(action.starts_at).removesuffix("Z"), "timeZone": "UTC"},
                "end": {"dateTime": utc(action.ends_at).removesuffix("Z"), "timeZone": "UTC"},
                "attendees": [
                    {"emailAddress": {"address": a}, "type": "required"} for a in action.attendees
                ],
            }
            if not isinstance(action, ChangeEvent):
                body["transactionId"] = str(approval_id)
        data, _ = self.call(
            "PATCH" if isinstance(action, ChangeEvent) else "POST",
            url,
            token=access,
            write=True,
            headers=headers,
            params=params,
            json=body,
        )
        key = data.get("id")
        if not isinstance(key, str) or not key:
            raise ProviderError(502, "The provider did not confirm the event ID.", uncertain=True)
        return "Provider saved the calendar event. ID: " + key


def graph_address(recipient):
    return ((recipient or {}).get("emailAddress") or {}).get("address") or ""


def graph_message(row):
    return {
        "id": row["id"],
        "thread_id": row.get("conversationId"),
        "subject": row.get("subject") or "(No subject)",
        "sender": graph_address(row.get("from")),
        "preview": (row.get("bodyPreview") or "")[:450],
    }


def graph_time(value: str) -> str:
    parsed = datetime.fromisoformat(value)
    return utc(parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC))
