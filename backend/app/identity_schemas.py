import re
from datetime import datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

Role = Literal["administrator", "executive"]
Visibility = Literal["private", "workspace"]


def normalize_email(value: str) -> str:
    return value.strip().casefold()


def is_account_email(value: str) -> bool:
    local, separator, domain = value.rpartition("@")
    if not separator or len(value) > 254 or not 1 <= len(local) <= 64:
        return False
    atom = r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+"
    if not re.fullmatch(rf"{atom}(?:\.{atom})*", local):
        return False
    try:
        ascii_domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        return False
    labels = ascii_domain.split(".")
    return (
        len(local) + 1 + len(ascii_domain) <= 254
        and len(labels) >= 2
        and not labels[-1].isdigit()
        and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
    )


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=1, max_length=160)

    @field_validator("full_name", mode="before")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value.isprintable():
            raise ValueError("Use a printable full name.")
        return value


class RegisterInput(ProfileInput):
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)
    password_confirmation: SecretStr = Field(min_length=1, max_length=128)


class PasswordChangeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: SecretStr = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=1, max_length=128)
    password_confirmation: SecretStr = Field(min_length=1, max_length=128)


class LoginInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return normalize_email(value) if isinstance(value, str) else value


class WorkspaceSwitch(BaseModel):
    workspace_id: UUID


class SettingsInput(BaseModel):
    timezone: str = Field(min_length=1, max_length=64)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Use a valid IANA timezone.") from exc
        return value


class PolicyInput(BaseModel):
    meeting_visibility: Visibility


class Profile(BaseModel):
    full_name: str
    email: str
    timezone: str
    setup_pending: bool
    onboarding_step: int
    has_password: bool
    local_email_verified: bool
    local_account_mail: bool


class WorkspaceCard(BaseModel):
    id: UUID
    name: str
    role: Role
    is_owner: bool = False


class AuditEntry(BaseModel):
    id: UUID
    actor_name: str | None
    action: str
    created_at: datetime


class Dashboard(BaseModel):
    user: Profile
    active_workspace: WorkspaceCard
    workspaces: list[WorkspaceCard]
    member_count: int
    meeting_visibility: Visibility
    audit_events: list[AuditEntry] | None
