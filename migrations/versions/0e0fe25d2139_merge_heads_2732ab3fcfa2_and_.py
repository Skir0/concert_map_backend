"""merge heads 2732ab3fcfa2 and f7d8e9f0a1b2

Revision ID: 0e0fe25d2139
Revises: 2732ab3fcfa2, f7d8e9f0a1b2
Create Date: 2026-11-08 20:55:46.271223

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0e0fe25d2139'
down_revision: Union[str, Sequence[str], None] = ('2732ab3fcfa2', 'f7d8e9f0a1b2')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
