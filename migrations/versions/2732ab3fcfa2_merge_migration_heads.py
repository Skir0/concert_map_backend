"""merge migration heads

Revision ID: 2732ab3fcfa2
Revises: 401e5325399b, f0a1b2c3d4e5
Create Date: 2026-10-29 18:09:54.730483

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2732ab3fcfa2'
down_revision: Union[str, Sequence[str], None] = ('401e5325399b', 'f0a1b2c3d4e5')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
