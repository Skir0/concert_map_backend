"""Add event subscriptions

Revision ID: f5a6b7c8d9e0
Revises: e7f8a9b0c1d2
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f5a6b7c8d9e0"
down_revision: Union[str, Sequence[str], None] = "e7f8a9b0c1d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_subscriptions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "user_id", name="uq_event_subscriptions_event_user"),
    )
    op.create_index("ix_event_subscriptions_event_id", "event_subscriptions", ["event_id"])
    op.create_index("ix_event_subscriptions_user_id", "event_subscriptions", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_event_subscriptions_user_id", table_name="event_subscriptions")
    op.drop_index("ix_event_subscriptions_event_id", table_name="event_subscriptions")
    op.drop_table("event_subscriptions")
