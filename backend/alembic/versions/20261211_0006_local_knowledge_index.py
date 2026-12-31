"""local knowledge index

Revision ID: 20261211_0006
Revises: 20261211_0005
Create Date: 2026-12-11 22:34:06.173429
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261211_0006"
down_revision: str | None = "20261211_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "knowledge_documents",
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("origin_id", sa.Uuid(), nullable=True),
        sa.Column("visibility", sa.String(length=16), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=True),
        sa.Column("upload", sa.LargeBinary(), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=12), nullable=False),
        sa.Column("error", sa.String(length=250), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('pdf','text','docx','email','meeting_transcript',"
            "'meeting_summary','conversation')",
            name="ck_knowledge_kind",
        ),
        sa.CheckConstraint(
            "state IN ('queued', 'indexing', 'ready', 'failed', 'deleting')",
            name="ck_knowledge_state",
        ),
        sa.CheckConstraint(
            "visibility IN ('private', 'workspace')", name="ck_knowledge_visibility"
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_knowledge_work", "knowledge_documents", ["state", "created_at"], unique=False
    )
    op.create_index(
        "ix_knowledge_workspace",
        "knowledge_documents",
        ["workspace_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("locator", sa.String(length=100), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["knowledge_documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_id", "revision", "position", name="uq_knowledge_chunk_position"
        ),
    )
    op.add_column(
        "conversation_messages",
        sa.Column("knowledge_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("conversation_messages", "knowledge_refs")
    op.drop_table("knowledge_chunks")
    op.drop_index("ix_knowledge_workspace", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_work", table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
