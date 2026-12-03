"""Add automatically maintained search vectors and GIN indexes."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import TSVECTOR

revision = "91f2a3b4c5d6"
down_revision = "65ea42b908ac"
branch_labels = None
depends_on = None


def upgrade():
    for table, expression in (
        ("events", "coalesce(title, '') || ' ' || coalesce(artist_name, '') || ' ' || coalesce(place_name, '') || ' ' || coalesce(city, '')"),
        ("news", "coalesce(title, '')"),
    ):
        op.add_column(table, sa.Column(
            "search_vector", TSVECTOR(),
            sa.Computed(f"to_tsvector('russian'::regconfig, {expression})", persisted=True),
        ))
        op.create_index(f"ix_{table}_search_vector", table, ["search_vector"], postgresql_using="gin")


def downgrade():
    for table in ("news", "events"):
        op.drop_index(f"ix_{table}_search_vector", table_name=table)
        op.drop_column(table, "search_vector")
