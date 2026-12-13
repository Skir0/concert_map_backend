"""disable demo accounts with publicly known passwords

The seed migration 1a2b3c4d5e6f used to create verified demo accounts
(admin@example.com and others) whose passwords were documented in the
repository. Remove their password hashes and invalidate issued tokens, so
that these accounts cannot sign in. Test environments assign passwords with
scripts/seed_test_users.py.

Revision ID: h1a2b3c4d5e6
Revises: g6h7i8j9k0l1
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "h1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "g6h7i8j9k0l1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEMO_EMAILS = ("admin@example.com", "user@example.com", "event-admin@example.com")


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE users SET password_hash = NULL, auth_version = auth_version + 1 "
            "WHERE email IN :emails"
        ).bindparams(sa.bindparam("emails", expanding=True)),
        {"emails": list(DEMO_EMAILS)},
    )


def downgrade() -> None:
    # The removed passwords are intentionally not restored.
    pass
