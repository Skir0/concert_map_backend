"""Track event submission reviews performed from Telegram.

Revision ID: eab123456789
Revises: 2732ab3fcfa2, f7d8e9f0a1b2
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "eab123456789"
down_revision: Union[str, Sequence[str], None] = (
    "2732ab3fcfa2",
    "f7d8e9f0a1b2",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "event_submissions",
        sa.Column("reviewed_by_telegram_id", sa.BigInteger(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("event_submissions", "reviewed_by_telegram_id")
