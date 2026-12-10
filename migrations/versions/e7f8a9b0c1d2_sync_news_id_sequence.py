"""Sync the news primary-key sequence with existing rows."""

from typing import Sequence, Union

from alembic import op

revision: str = "e7f8a9b0c1d2"
down_revision: Union[str, Sequence[str], None] = "91f2a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE SEQUENCE IF NOT EXISTS news_id_seq OWNED BY news.id")
    op.execute("ALTER TABLE news ALTER COLUMN id SET DEFAULT nextval('news_id_seq')")
    op.execute(
        "SELECT setval('news_id_seq', "
        "COALESCE((SELECT MAX(id) FROM news), 0) + 1, false)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE news ALTER COLUMN id DROP DEFAULT")
    op.execute("DROP SEQUENCE IF EXISTS news_id_seq")
