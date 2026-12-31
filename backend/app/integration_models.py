from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.productivity_models import Owned
from app.workflow_models import Base


class OAuthAttempt(Base):
    __tablename__ = "oauth_attempts"
    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    browser_hash: Mapped[str] = mapped_column(String(64))
    verifier: Mapped[str] = mapped_column(String(100))
    provider: Mapped[str] = mapped_column(String(12))
    purpose: Mapped[str] = mapped_column(String(12))
    application: Mapped[str | None] = mapped_column(String(24))
    return_to_setup: Mapped[bool] = mapped_column(Boolean, server_default="false")
    session_hash: Mapped[str | None] = mapped_column(String(64))
    workspace_id: Mapped[UUID | None] = mapped_column(Uuid)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class GoogleIdentity(Base):
    __tablename__ = "google_identities"
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)


class ProviderConnection(Owned, Base):
    __tablename__ = "provider_connections"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id", "owner_id", "provider", "application", name="uq_provider_application"
        ),
    )
    provider: Mapped[str] = mapped_column(String(12))
    application: Mapped[str] = mapped_column(String(24), server_default="bundle")
    subject: Mapped[str] = mapped_column(String(255))
    label: Mapped[str] = mapped_column(String(254))
    encrypted_token: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    scopes: Mapped[list[str]] = mapped_column(JSONB)


class ApplicationPreference(Base):
    __tablename__ = "application_preferences"
    __table_args__ = (
        ForeignKeyConstraint(
            ("workspace_id", "owner_id"),
            ("workspace_memberships.workspace_id", "workspace_memberships.user_id"),
            ondelete="CASCADE",
        ),
    )
    workspace_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    application: Mapped[str] = mapped_column(String(24), primary_key=True)
    mock: Mapped[bool] = mapped_column(Boolean, server_default="false")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    synced_connection_id: Mapped[UUID | None] = mapped_column(Uuid)
    last_error: Mapped[str | None] = mapped_column(String(160))
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LiveApproval(Owned, Base):
    __tablename__ = "live_approvals"
    __table_args__ = (
        UniqueConstraint("workspace_id", "owner_id", "request_id", name="uq_live_approval_request"),
        Index("ix_live_approval_scope", "workspace_id", "owner_id", "created_at"),
    )
    request_id: Mapped[UUID] = mapped_column(Uuid)
    connection_id: Mapped[UUID] = mapped_column(Uuid)
    provider: Mapped[str] = mapped_column(String(12))
    account: Mapped[str] = mapped_column(String(254))
    payload: Mapped[dict] = mapped_column(JSONB)
    fingerprint: Mapped[str] = mapped_column(String(64))
    permission_versions: Mapped[dict | None] = mapped_column(JSONB)
    supersedes_id: Mapped[UUID | None] = mapped_column(Uuid, unique=True)
    status: Mapped[str] = mapped_column(String(12))
    receipt: Mapped[str | None] = mapped_column(String(512))
    dispatch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
