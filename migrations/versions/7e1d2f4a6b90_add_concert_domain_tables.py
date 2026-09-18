"""add concert domain tables

Revision ID: 7e1d2f4a6b90
Revises: 89b290da22f2
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7e1d2f4a6b90"
down_revision: Union[str, Sequence[str], None] = "89b290da22f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The current Artist model no longer manages audit timestamps. Keep the
    # legacy columns for existing databases, but make inserts compatible with
    # the model.
    op.alter_column(
        "artists",
        "created_at",
        server_default=sa.text("CURRENT_TIMESTAMP"),
    )
    op.alter_column(
        "artists",
        "updated_at",
        server_default=sa.text("CURRENT_TIMESTAMP"),
    )

    op.create_table(
        "concerts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("kudago_id", sa.Integer(), nullable=False),
        sa.Column("artist_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("place_name", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("event_url", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["artist_id"], ["artists.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("kudago_id"),
    )

    op.create_table(
        "groups",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("concert_id", sa.Integer(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("departure_city", sa.Text(), nullable=True),
        sa.Column("transport", sa.Text(), nullable=True),
        sa.Column("company_style", sa.Text(), nullable=False),
        sa.Column("telegram_chat_id", sa.BigInteger(), nullable=True),
        sa.Column("telegram_invite_url", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["concert_id"], ["concerts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("telegram_chat_id"),
    )

    op.create_table(
        "applications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("concert_id", sa.Integer(), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("departure_city", sa.Text(), nullable=True),
        sa.Column("transport", sa.Text(), nullable=True),
        sa.Column("company_style", sa.Text(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["concert_id"], ["concerts.id"]),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "concert_id",
            "telegram_user_id",
            name="uq_applications_concert_user",
        ),
    )


def downgrade() -> None:
    op.drop_table("applications")
    op.drop_table("groups")
    op.drop_table("concerts")
