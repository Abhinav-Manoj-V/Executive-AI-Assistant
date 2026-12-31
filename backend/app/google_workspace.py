"""Bounded Google Workspace reads used by the existing provider and approval APIs."""

import re
from base64 import urlsafe_b64decode
from datetime import date, datetime, time
from email.utils import parseaddr
from pathlib import PurePath
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException

GOOGLE = "https://www.googleapis.com"
GMAIL_ROOT = GOOGLE + "/gmail/v1/users/me"
EVENTS = GOOGLE + "/calendar/v3/calendars/primary/events"
DRIVE = GOOGLE + "/drive/v3/files"
MAX_FILE = 8 * 1024 * 1024
PDF = "application/pdf"
NATIVE = {
    "application/vnd.google-apps.document",
    "application/vnd.google-apps.spreadsheet",
    "application/vnd.google-apps.presentation",
}
DOWNLOAD = {
    PDF,
    "text/plain",
    "text/csv",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def field_headers(message):
    return {
        item["name"].casefold(): item["value"]
        for item in (message.get("payload") or {}).get("headers", [])
        if isinstance(item.get("name"), str) and isinstance(item.get("value"), str)
    }


def display_mail(message, *, message_id=None, thread_id=None):
    fields = field_headers(message)
    return {
        "id": message_id or message["id"],
        "thread_id": message.get("threadId") or thread_id,
        "subject": (fields.get("subject") or "(No subject)")[:500],
        "sender": fields.get("from", "")[:254],
        "preview": (message.get("snippet") or "")[:450],
    }


def gmail_list(call, token, query=None):
    params = {"maxResults": 5}
    if query:
        params["q"] = query
    else:
        params["labelIds"] = "INBOX"
    data, _ = call("GET", GMAIL_ROOT + "/messages", token=token, params=params)
    output = []
    for row in data.get("messages", [])[:5]:
        msg, _ = call(
            "GET",
            GMAIL_ROOT + "/messages/" + quote(row["id"], safe=""),
            token=token,
            params=[
                ("format", "metadata"),
                ("metadataHeaders", "Subject"),
                ("metadataHeaders", "From"),
            ],
        )
        output.append(display_mail(msg, message_id=row["id"], thread_id=row.get("threadId")))
    return output


def plain_part(payload):
    """Read a bounded inline plain-text body and skip MIME attachments."""
    parts = [payload]
    for _ in range(40):
        if not parts:
            break
        part = parts.pop()
        if part.get("filename"):
            continue
        if part.get("mimeType") == "text/plain":
            data = (part.get("body") or {}).get("data")
            if isinstance(data, str) and len(data) <= 120_000:
                try:
                    return urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode(
                        "utf-8", errors="replace"
                    )[:8000]
                except ValueError:
                    return ""
        parts.extend(reversed((part.get("parts") or [])[:40]))
    return ""


def gmail_thread(call, token, key):
    data, _ = call(
        "GET",
        GMAIL_ROOT + "/threads/" + quote(key, safe=""),
        token=token,
        params={"format": "full"},
    )
    return {
        "id": key,
        "messages": [
            {
                **display_mail(row, thread_id=key),
                "body": plain_part(row.get("payload") or {}) or (row.get("snippet") or "")[:450],
            }
            for row in data.get("messages", [])[-12:]
        ],
    }


def reply_target(call, token, thread_id, message_id):
    message, _ = call(
        "GET",
        GMAIL_ROOT + "/messages/" + quote(message_id, safe=""),
        token=token,
        params=[
            ("format", "metadata"),
            ("metadataHeaders", "Subject"),
            ("metadataHeaders", "From"),
            ("metadataHeaders", "Reply-To"),
            ("metadataHeaders", "Message-ID"),
            ("metadataHeaders", "References"),
        ],
    )
    fields = field_headers(message)
    recipient = parseaddr(fields.get("reply-to") or fields.get("from", ""))[1]
    message_header = fields.get("message-id", "").strip()
    ids = r"<[^\s<>@]+@[^\s<>@]+>"
    subject = " ".join((fields.get("subject") or "(No subject)").split())
    subject = subject if subject.lower().startswith("re:") else "Re: " + subject
    if (
        message.get("threadId") != thread_id
        or not valid_reply_address(recipient)
        or not re.fullmatch(ids, message_header)
        or len(message_header) > 250
        or len(subject) > 160
    ):
        raise HTTPException(409, "This message cannot be used to create a threaded reply.")
    references = re.findall(ids, fields.get("references", "")[:2048])[-5:]
    return recipient, subject, message_header, " ".join([*references, message_header])


def valid_reply_address(value):
    return len(value) <= 254 and re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[A-Za-z]{2,}", value)


def google_calendar_busy(call, token, start, end, *, exclude=None):
    params = {
        "timeMin": start.isoformat(),
        "timeMax": end.isoformat(),
        "singleEvents": "true",
        "showDeleted": "false",
        "orderBy": "startTime",
        "maxResults": 250,
    }
    busy = []
    for _ in range(6):
        data, _ = call("GET", EVENTS, token=token, params=params)
        for row in data.get("items", []):
            if (
                row.get("id") == exclude
                or row.get("status") == "cancelled"
                or row.get("transparency") == "transparent"
                or any(
                    item.get("self") and item.get("responseStatus") == "declined"
                    for item in row.get("attendees", [])
                )
            ):
                continue
            try:
                left = calendar_time(row["start"], data.get("timeZone"))
                right = calendar_time(row["end"], data.get("timeZone"))
            except (KeyError, ValueError, TypeError, ZoneInfoNotFoundError):
                raise HTTPException(502, "Calendar availability could not be confirmed.") from None
            if left < end and start < right:
                busy.append({"starts_at": max(left, start), "ends_at": min(right, end)})
        cursor = data.get("nextPageToken")
        if not cursor:
            return busy
        params["pageToken"] = cursor
    raise HTTPException(409, "Choose a shorter interval to confirm calendar availability.")


def calendar_time(part, timezone):
    if part.get("dateTime"):
        moment = datetime.fromisoformat(part["dateTime"])
        if moment.tzinfo is not None:
            return moment
        return moment.replace(tzinfo=ZoneInfo(part.get("timeZone") or timezone))
    return datetime.combine(date.fromisoformat(part["date"]), time.min, ZoneInfo(timezone))


def drive_list(call, token, query, cursor):
    params = {
        "q": "trashed = false and mimeType != 'application/vnd.google-apps.folder'",
        "pageSize": 25,
        "orderBy": "modifiedTime desc",
        "fields": (
            "nextPageToken,files(id,name,mimeType,modifiedTime,size,capabilities/canDownload)"
        ),
    }
    if query:
        literal = query.replace("\\", "\\\\").replace("'", "\\'")
        params["q"] += f" and name contains '{literal}'"
    if cursor:
        params["pageToken"] = cursor
    result, _ = call("GET", DRIVE, token=token, params=params)
    return {
        "files": [
            {
                "id": item["id"],
                "name": item["name"][:250],
                "mime_type": item["mimeType"],
                "modified_at": item.get("modifiedTime"),
                "downloadable": item.get("capabilities", {}).get("canDownload") is True
                and item["mimeType"] in NATIVE | DOWNLOAD,
            }
            for item in result.get("files", [])
        ],
        "next_page": result.get("nextPageToken"),
    }


def drive_download(call, fetch_bytes, token, key):
    url = DRIVE + "/" + quote(key, safe="")
    item, _ = call(
        "GET",
        url,
        token=token,
        params={
            "fields": "name,mimeType,size,trashed,capabilities/canDownload",
            "supportsAllDrives": "true",
        },
    )
    if item.get("trashed") or item.get("capabilities", {}).get("canDownload") is not True:
        raise HTTPException(403, "The provider does not allow downloading this file.")
    mime = item.get("mimeType")
    if mime in NATIVE:
        url += "/export"
        params = {"mimeType": PDF}
        mime = PDF
    elif mime in DOWNLOAD:
        params = {"alt": "media", "supportsAllDrives": "true"}
        size = item.get("size")
        if isinstance(size, str) and size.isdecimal() and int(size) > MAX_FILE:
            raise HTTPException(413, "The Drive file exceeds the 8 MiB retrieval limit.")
    else:
        raise HTTPException(415, "This Drive file type is not supported for download.")
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", PurePath(item.get("name", "document")).name)[:120]
    name = name.strip(" .") or "document"
    if mime == PDF and not name.casefold().endswith(".pdf"):
        name += ".pdf"
    return fetch_bytes(url, token, params, MAX_FILE), mime, name
