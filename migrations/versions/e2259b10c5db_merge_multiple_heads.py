"""merge multiple heads

Revision ID: e2259b10c5db
Revises: ab26cd27ef28, b1c2d3e4f5a6
Create Date: 2026-11-28 16:01:23.222225

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e2259b10c5db'
down_revision: Union[str, Sequence[str], None] = ('ab26cd27ef28', 'b1c2d3e4f5a6')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
