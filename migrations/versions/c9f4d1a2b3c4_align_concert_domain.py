"""align concert domain tables with the public API

Revision ID: c9f4d1a2b3c4
Revises: a6723e2176bb
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9f4d1a2b3c4"
down_revision: Union[str, Sequence[str], None] = "a6723e2176bb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.rename_table("events", "concerts")

    op.add_column("concerts", sa.Column("artist_name", sa.Text(), nullable=True))
    op.execute(
        sa.text(
            """
            UPDATE concerts AS c
            SET artist_name = a.name
            FROM artists AS a
            WHERE c.artist_id = a.id
            """
        )
    )
    op.drop_constraint("events_artist_id_fkey", "concerts", type_="foreignkey")
    op.drop_column("concerts", "artist_id")
    op.alter_column("concerts", "place_name", nullable=True)
    op.alter_column("concerts", "latitude", nullable=True)
    op.alter_column("concerts", "longitude", nullable=True)
    op.alter_column("concerts", "event_url", nullable=True)

    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("nickname", sa.Text(), nullable=False, server_default=""),
        sa.Column("telegram_url", sa.Text(), nullable=True),
        sa.Column("city", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(
        sa.text(
            """
            INSERT INTO users (id)
            SELECT DISTINCT telegram_user_id
            FROM applications
            ON CONFLICT (id) DO NOTHING
            """
        )
    )

    op.drop_constraint(
        "applications_concert_id_fkey",
        "applications",
        type_="foreignkey",
    )
    op.alter_column(
        "applications",
        "telegram_user_id",
        new_column_name="user_id",
    )
    op.drop_column("applications", "purpose")
    op.drop_column("applications", "departure_city")
    op.drop_column("applications", "transport")
    op.drop_column("applications", "company_style")
    op.create_foreign_key(
        "applications_concert_id_fkey",
        "applications",
        "concerts",
        ["concert_id"],
        ["id"],
    )
    op.create_foreign_key(
        "applications_user_id_fkey",
        "applications",
        "users",
        ["user_id"],
        ["id"],
    )
    op.drop_constraint(
        "uq_applications_concert_user",
        "applications",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_applications_concert_user",
        "applications",
        ["concert_id", "user_id"],
    )

    op.drop_constraint(
        "groups_concert_id_fkey",
        "groups",
        type_="foreignkey",
    )
    op.drop_column("groups", "purpose")
    op.drop_column("groups", "transport")
    op.drop_column("groups", "company_style")
    op.drop_constraint(
        "groups_telegram_chat_id_key",
        "groups",
        type_="unique",
    )
    op.drop_column("groups", "telegram_chat_id")
    op.add_column(
        "groups",
        sa.Column(
            "shared_accommodation",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column("groups", sa.Column("average_age", sa.Text(), nullable=True))
    op.add_column(
        "groups",
        sa.Column(
            "current_people_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "groups",
        sa.Column("max_people_count", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "groups_concert_id_fkey",
        "groups",
        "concerts",
        ["concert_id"],
        ["id"],
    )


def downgrade() -> None:
    raise NotImplementedError("Downgrade is not supported for this schema change")
