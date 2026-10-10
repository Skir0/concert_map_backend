"""merge auth and event indexes heads

Revision ID: 0f0f56cd2da4
Revises: e3f4a5b6c7d8, f2e3a4b5c6d7
Create Date: 2026-10-09 16:39:47.216480

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0f0f56cd2da4'
down_revision: Union[str, Sequence[str], None] = ('e3f4a5b6c7d8', 'f2e3a4b5c6d7')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
