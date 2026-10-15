"""Store Telegram chat IDs for event groups."""

from alembic import op
import sqlalchemy as sa


revision = "ab12cd34ef56"
down_revision = "0f0f56cd2da4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE groups "
        "ADD COLUMN IF NOT EXISTS telegram_chat_id BIGINT"
    )


def downgrade() -> None:
    op.drop_column("groups", "telegram_chat_id")
