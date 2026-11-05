"""merge remaining migration heads

Revision ID: aee549b05fa5
Revises: 8d4c7c6e9f11, ab12cd34ef56
Create Date: 2026-10-16 01:16:08.798416

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'aee549b05fa5'
down_revision: Union[str, Sequence[str], None] = ('8d4c7c6e9f11', 'ab12cd34ef56')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
