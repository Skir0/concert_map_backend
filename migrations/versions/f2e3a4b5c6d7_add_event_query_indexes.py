"""add event query indexes

Revision ID: f2e3a4b5c6d7
Revises: d2e3f4a5b6c7
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2e3a4b5c6d7"
down_revision: Union[str, Sequence[str], None] = "d2e3f4a5b6c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_events_starts_at",
        "events",
        ["starts_at", "id"],
    )
    op.create_index(
        "ix_events_city_lower",
        "events",
        [sa.text("lower(btrim(city))")],
    )
    op.drop_index("ix_events_city", table_name="events")


def downgrade() -> None:
    op.create_index("ix_events_city", "events", ["city"])
    op.drop_index("ix_events_city_lower", table_name="events")
    op.drop_index("ix_events_starts_at", table_name="events")