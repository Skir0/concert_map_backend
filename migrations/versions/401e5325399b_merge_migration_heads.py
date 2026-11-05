"""merge migration heads

Revision ID: 401e5325399b
Revises: aee549b05fa5, d8e9f0a1b2c3
Create Date: 2026-10-28 16:37:23.153279

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '401e5325399b'
down_revision: Union[str, Sequence[str], None] = ('aee549b05fa5', 'd8e9f0a1b2c3')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
