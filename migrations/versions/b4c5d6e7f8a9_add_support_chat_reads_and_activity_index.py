"""add support chat read cursors and activity index

Revision ID: b4c5d6e7f8a9
Revises: 01a5bc9c9aa0
Create Date: 2026-11-30 17:20:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b4c5d6e7f8a9"
down_revision: Union[str, Sequence[str], None] = "01a5bc9c9aa0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "support_chat_reads",
        sa.Column("chat_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("last_read_message_id", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["chat_id"], ["support_chats.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("chat_id", "user_id"),
    )
    op.create_index("ix_support_chat_reads_user", "support_chat_reads", ["user_id", "updated_at"], unique=False)
    op.create_index(
        "ix_support_chats_activity",
        "support_chats",
        [sa.text("COALESCE(last_message_at, created_at)"), "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_support_chats_activity", table_name="support_chats")
    op.drop_index("ix_support_chat_reads_user", table_name="support_chat_reads")
    op.drop_table("support_chat_reads")
