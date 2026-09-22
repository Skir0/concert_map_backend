"""make event artist nullable

Revision ID: 17e3ce7eef29
Revises: 2f5236c30130
Create Date: 2026-09-22 20:16:06.233323

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '17e3ce7eef29'
down_revision: Union[str, Sequence[str], None] = '2f5236c30130'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
