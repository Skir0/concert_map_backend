"""Add role and assignment table for event-admins.

Revision ID: f7d8e9f0a1b2
Revises: f0a1b2c3d4e5
"""

from alembic import op
import sqlalchemy as sa


revision = "f7d8e9f0a1b2"
down_revision = "f0a1b2c3d4e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_admin_events",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "event_id"),
    )
    op.create_index("ix_event_admin_events_event_id", "event_admin_events", ["event_id"])

    roles = sa.table("roles", sa.column("id", sa.Integer), sa.column("name", sa.String))
    op.bulk_insert(roles, [{"name": "event-admin"}])


def downgrade() -> None:
    op.drop_index("ix_event_admin_events_event_id", table_name="event_admin_events")
    op.execute(sa.text("DELETE FROM roles WHERE name = 'event-admin'"))
    op.drop_table("event_admin_events")

