"""replace event subscriptions with nullable application group_id

Revision ID: g6h7i8j9k0l1
Revises: f5a6b7c8d9e0
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "g6h7i8j9k0l1"
down_revision: Union[str, Sequence[str], None] = "f5a6b7c8d9e0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("applications", "group_id", existing_type=sa.Integer(), nullable=True)

    op.execute(sa.text("""
        INSERT INTO applications (event_id, user_id, group_id)
        SELECT event_id, user_id, NULL
        FROM event_subscriptions
        ON CONFLICT (event_id, user_id) DO NOTHING
    """))

    op.drop_index("ix_event_subscriptions_user_id", table_name="event_subscriptions")
    op.drop_index("ix_event_subscriptions_event_id", table_name="event_subscriptions")
    op.drop_table("event_subscriptions")


def downgrade() -> None:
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

    op.execute(sa.text("""
        INSERT INTO event_subscriptions (event_id, user_id)
        SELECT event_id, user_id
        FROM applications
        WHERE group_id IS NULL
        ON CONFLICT (event_id, user_id) DO NOTHING
    """))

