"""keep deleted Timepad events deleted, store source address, one active sync

Revision ID: i1a2b3c4d5e6
Revises: h1a2b3c4d5e6
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "i1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "h1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ACTIVE = "status IN ('queued', 'running')"


def upgrade() -> None:
    op.add_column("events", sa.Column("source_address", sa.Text(), nullable=True))
    op.create_table(
        "excluded_timepad_events",
        sa.Column("timepad_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    # Unfinished runs would block the new index; no sync survives a migration.
    op.execute(
        "UPDATE sync_runs SET status = 'failed', error = 'Interrupted by application restart', "
        f"finished_at = now() WHERE {ACTIVE}"
    )
    # d9ab379f8486 already drops the old per-city index; some databases may
    # still have it.
    op.drop_index("uq_sync_runs_active_city", table_name="sync_runs", if_exists=True)
    op.create_index(
        "uq_sync_runs_single_active", "sync_runs", [sa.text(f"({ACTIVE})")],
        unique=True, postgresql_where=sa.text(ACTIVE),
    )


def downgrade() -> None:
    op.drop_index("uq_sync_runs_single_active", table_name="sync_runs")
    op.drop_table("excluded_timepad_events")
    op.drop_column("events", "source_address")
