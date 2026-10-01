"""add incremental sync counters

Revision ID: c1d2e3f4a5b6
Revises: b7c8d9e0f1a2
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c1d2e3f4a5b6"
down_revision: Union[str, Sequence[str], None] = "b7c8d9e0f1a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "sync_runs",
        sa.Column("inserted", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "sync_runs",
        sa.Column("updated", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "sync_runs",
        sa.Column("unchanged", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "sync_runs",
        sa.Column("current_page", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_index(
        "uq_sync_runs_active_city",
        "sync_runs",
        ["city"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )


def downgrade() -> None:
    op.drop_index("uq_sync_runs_active_city", table_name="sync_runs")
    op.drop_column("sync_runs", "current_page")
    op.drop_column("sync_runs", "unchanged")
    op.drop_column("sync_runs", "updated")
    op.drop_column("sync_runs", "inserted")
