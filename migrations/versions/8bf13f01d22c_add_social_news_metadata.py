"""Add source metadata to shared news records.

Revision ID: 8bf13f01d22c
Revises: d9ab379f8486
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8bf13f01d22c"
down_revision: Union[str, Sequence[str], None] = "d9ab379f8486"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("news", sa.Column("platform", sa.String(length=32), nullable=True))
    op.add_column(
        "news",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("news", sa.Column("source_url", sa.Text(), nullable=True))
    op.add_column("news", sa.Column("external_id", sa.Text(), nullable=True))
    op.add_column(
        "news",
        sa.Column("notification_sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_unique_constraint(
        "uq_news_event_source_external",
        "news",
        ["event_id", "source_url", "external_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_news_event_source_external", "news", type_="unique")
    op.drop_column("news", "notification_sent_at")
    op.drop_column("news", "external_id")
    op.drop_column("news", "source_url")
    op.drop_column("news", "published_at")
    op.drop_column("news", "platform")
