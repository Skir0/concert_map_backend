"""Add moderation queue for user event proposals and XP tracking.

Revision ID: d8e9f0a1b2c3
Revises: c7d8e9f0a1b2
Create Date: 2026-10-28 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d8e9f0a1b2c3"
down_revision: Union[str, Sequence[str], None] = "c7d8e9f0a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("experience_points", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "event_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("venue_name", sa.String(length=255), nullable=False),
        sa.Column("venue_address", sa.String(length=255), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("website_url", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("organizer_name", sa.String(length=255), nullable=True),
        sa.Column("artist_name", sa.String(length=255), nullable=True),
        sa.Column("source_type", sa.String(length=40), nullable=False, server_default="site"),
        sa.Column(
            "status",
            sa.Enum("pending", "approved", "rejected", name="submission_status", native_enum=False),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_by_admin_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duplicate_of_event_id", sa.Integer(), sa.ForeignKey("events.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_event_submissions_user_id", "event_submissions", ["user_id"])
    op.create_index("ix_event_submissions_starts_at", "event_submissions", ["starts_at"])
    op.create_index("ix_event_submissions_status", "event_submissions", ["status"])
    op.create_index("ix_event_submissions_reviewed_by_admin_id", "event_submissions", ["reviewed_by_admin_id"])

    op.create_table(
        "user_experience_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_type", sa.String(length=60), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=True),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_experience_logs_user_id", "user_experience_logs", ["user_id"])

    op.alter_column("users", "experience_points", server_default=None)


def downgrade() -> None:
    op.drop_index("ix_user_experience_logs_user_id", table_name="user_experience_logs")
    op.drop_table("user_experience_logs")
    op.drop_index("ix_event_submissions_reviewed_by_admin_id", table_name="event_submissions")
    op.drop_index("ix_event_submissions_status", table_name="event_submissions")
    op.drop_index("ix_event_submissions_starts_at", table_name="event_submissions")
    op.drop_index("ix_event_submissions_user_id", table_name="event_submissions")
    op.drop_table("event_submissions")
    op.drop_column("users", "experience_points")

