"""make event artist nullable

Revision ID: 2f5236c30130
Revises: de27ee331280
Create Date: 2026-09-22 20:15:59.881787

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2f5236c30130'
down_revision: Union[str, Sequence[str], None] = 'de27ee331280'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
