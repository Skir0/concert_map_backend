"""Allow global news and enforce news ownership shape.

Revision ID: b1c2d3e4f5a6
Revises: 401e5325399b
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b1c2d3e4f5a6"
down_revision: Union[str, Sequence[str], None] = "401e5325399b"
branch_labels: Union[str, Sequence[str], None] = None
# The news table is created on a separate branch. Keep the existing ancestry
# for databases that already applied this revision, but order fresh upgrades.
depends_on: Union[str, Sequence[str], None] = "2b3c4d5e6f7a"


def upgrade() -> None:
    op.alter_column("news", "event_id", existing_type=sa.Integer(), nullable=True)
    op.add_column(
        "news",
        sa.Column("is_global", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_news_is_global", "news", ["is_global"])
    op.create_check_constraint(
        "ck_news_global_event_consistency",
        "news",
        "(is_global = true AND event_id IS NULL) OR (is_global = false AND event_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_news_global_event_consistency", "news", type_="check")
    op.drop_index("ix_news_is_global", table_name="news")
    op.drop_column("news", "is_global")
    op.alter_column("news", "event_id", existing_type=sa.Integer(), nullable=False)

