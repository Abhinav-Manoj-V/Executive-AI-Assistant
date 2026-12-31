from dataclasses import dataclass

from app.integration_providers import CALENDAR, DRIVE_READ, GMAIL, GOOGLE, GOOGLE_IDENTITY
from app.integration_schemas import Provider


@dataclass(frozen=True)
class Application:
    name: str
    description: str
    provider: Provider | None = None
    permissions: tuple[str, ...] = ()

    def oauth_scopes(self) -> tuple[str, ...]:
        identity = GOOGLE_IDENTITY if self.provider == "google" else ("offline_access", "User.Read")
        return (*identity, *self.permissions)


APPLICATIONS = {
    "gmail": Application("Gmail", "Read email and send approved messages.", "google", GMAIL),
    "google_calendar": Application(
        "Google Calendar", "Read and manage events on calendars you own.", "google", (CALENDAR,)
    ),
    "google_drive": Application(
        "Google Drive",
        "Find files and retrieve supported documents with read-only access.",
        "google",
        (DRIVE_READ,),
    ),
    "outlook": Application(
        "Microsoft Outlook",
        "Read email and send approved messages.",
        "microsoft",
        ("Mail.Read", "Mail.Send"),
    ),
    "microsoft_calendar": Application(
        "Microsoft Calendar",
        "Read events and make approved calendar changes.",
        "microsoft",
        ("Calendars.ReadWrite",),
    ),
    "google_tasks": Application(
        "Google Tasks",
        "Authorize read-only task access for a future workflow.",
        "google",
        (GOOGLE + "/auth/tasks.readonly",),
    ),
    "slack": Application("Slack", "Workspace messaging access is pending project scope review."),
    "jira": Application("Jira", "Issue tracking access is pending project scope review."),
    "crm": Application(
        "CRM", "The customer relationship management provider is pending selection."
    ),
    "meeting_platform": Application(
        "Meeting platforms", "External meeting artifact access is pending project scope review."
    ),
}

RESOURCE_APPLICATIONS = {
    ("google", "inbox"): "gmail",
    ("google", "calendar"): "google_calendar",
    ("microsoft", "inbox"): "outlook",
    ("microsoft", "calendar"): "microsoft_calendar",
}


def normalize_scopes(scopes) -> set[str]:
    return {scope.casefold().removeprefix("https://graph.microsoft.com/") for scope in scopes}
