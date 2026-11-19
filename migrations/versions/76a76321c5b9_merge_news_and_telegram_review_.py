"""Merge news and Telegram review migrations

Revision ID: 76a76321c5b9
Revises: 2b3c4d5e6f7a, eab123456789
Create Date: 2026-11-20 00:23:18.974386

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '76a76321c5b9'
down_revision: Union[str, Sequence[str], None] = ('2b3c4d5e6f7a', 'eab123456789')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
