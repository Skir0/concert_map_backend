"""merge migration heads

Revision ID: e6f7a8b9c0d1
Revises: ba5b09a6ef5f, d4e5f6a7b8c9
"""

from typing import Sequence, Union


revision: str = "e6f7a8b9c0d1"
down_revision: Union[str, Sequence[str], None] = (
    "ba5b09a6ef5f",
    "d4e5f6a7b8c9",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
