"""Add user avatar storage key."""
from alembic import op
import sqlalchemy as sa

revision = "65ea42b908ac"
down_revision = "b4c5d6e7f8a9"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("avatar_key", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("users", "avatar_key")
