"""Fix legacy users schema for auth.

Revision ID: c95f8d7b2a13
Revises: e6f7a8b9c0d1
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision = "c95f8d7b2a13"
down_revision = "e6f7a8b9c0d1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("users")}

    if "name" not in columns and "nickname" in columns:
        op.alter_column("users", "nickname", new_column_name="name", existing_type=sa.Text())
        columns = {column["name"] for column in inspector.get_columns("users")}

    for column_name, column_type in (
        ("age", sa.Integer()),
        ("email", sa.Text()),
        ("password_hash", sa.Text()),
    ):
        if column_name not in columns:
            op.add_column("users", sa.Column(column_name, column_type, nullable=True))

    unique_constraints = {constraint.get("name") for constraint in inspector.get_unique_constraints("users")}
    if "uq_users_email" not in unique_constraints and "email" in columns:
        op.create_unique_constraint("uq_users_email", "users", ["email"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("users")}

    unique_constraints = {constraint.get("name") for constraint in inspector.get_unique_constraints("users")}
    if "uq_users_email" in unique_constraints:
        op.drop_constraint("uq_users_email", "users", type_="unique")

    for column_name in ("password_hash", "email", "age"):
        if column_name in columns:
            op.drop_column("users", column_name)

    if "nickname" not in columns and "name" in columns:
        op.alter_column("users", "name", new_column_name="nickname", existing_type=sa.Text())
