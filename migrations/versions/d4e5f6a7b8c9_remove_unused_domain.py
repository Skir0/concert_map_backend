"""remove unused domain tables and rename concerts to events

Revision ID: d4e5f6a7b8c9
Revises: c9f4d1a2b3c4
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c9f4d1a2b3c4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table("applications")
    op.drop_table("groups")
    op.drop_table("users")
    op.drop_column("concerts", "artist_name")
    op.rename_table("concerts", "events")


def downgrade() -> None:
    op.rename_table("events", "concerts")
    op.add_column(
        "concerts",
        sa.Column("artist_name", sa.Text(), nullable=True),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("nickname", sa.Text(), nullable=False),
        sa.Column("telegram_url", sa.Text(), nullable=True),
        sa.Column("city", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "groups",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("concert_id", sa.Integer(), nullable=False),
        sa.Column("departure_city", sa.Text(), nullable=True),
        sa.Column("shared_accommodation", sa.Boolean(), nullable=False),
        sa.Column("average_age", sa.Text(), nullable=True),
        sa.Column("telegram_invite_url", sa.Text(), nullable=True),
        sa.Column("current_people_count", sa.Integer(), nullable=False),
        sa.Column("max_people_count", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["concert_id"], ["concerts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "applications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("concert_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["concert_id"], ["concerts.id"]),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "concert_id",
            "user_id",
            name="uq_applications_concert_user",
        ),
    )
