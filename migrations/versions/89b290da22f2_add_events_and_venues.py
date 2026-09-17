"""add events and venues

Revision ID: 89b290da22f2
Revises: c84fba892e11
Create Date: 2026-09-16 09:24:43.803906
"""

from typing import Sequence, Union

from alembic import op


revision: str = "89b290da22f2"
down_revision: Union[str, Sequence[str], None] = "c84fba892e11"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass