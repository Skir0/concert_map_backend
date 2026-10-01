"""add event city

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d2e3f4a5b6c7"
down_revision: Union[str, Sequence[str], None] = "c1d2e3f4a5b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("events", sa.Column("city", sa.Text(), nullable=True))
    op.create_index("ix_events_city", "events", ["city"])


def downgrade() -> None:
    op.drop_index("ix_events_city", table_name="events")
    op.drop_column("events", "city")
