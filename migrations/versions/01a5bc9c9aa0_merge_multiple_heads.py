"""merge multiple heads

Revision ID: 01a5bc9c9aa0
Revises: e2259b10c5db, f4a1b2c3d4e5
Create Date: 2026-11-28 18:33:13.133841

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '01a5bc9c9aa0'
down_revision: Union[str, Sequence[str], None] = ('e2259b10c5db', 'f4a1b2c3d4e5')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
