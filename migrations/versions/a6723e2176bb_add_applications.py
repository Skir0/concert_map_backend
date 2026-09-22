"""add applications

Revision ID: a6723e2176bb
Revises: 17e3ce7eef29
Create Date: 2026-09-22 20:21:21.155807

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a6723e2176bb'
down_revision: Union[str, Sequence[str], None] = '17e3ce7eef29'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
