"""Add RBAC roles, permissions, and administrator audit history.

Revision ID: c7d8e9f0a1b2
Revises: ab12cd34ef56
"""

from alembic import op
import sqlalchemy as sa


revision = "c7d8e9f0a1b2"
down_revision = "ab12cd34ef56"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=50), nullable=False, unique=True),
    )
    op.create_table(
        "permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=100), nullable=False, unique=True),
    )
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("permission_id", sa.Integer(), sa.ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("before", sa.JSON(), nullable=True),
        sa.Column("after", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_admin_audit_logs_actor_user_id", "admin_audit_logs", ["actor_user_id"])

    roles = sa.table("roles", sa.column("id", sa.Integer), sa.column("name", sa.String))
    permissions = sa.table("permissions", sa.column("id", sa.Integer), sa.column("code", sa.String))
    user_roles = sa.table("user_roles", sa.column("user_id", sa.Integer), sa.column("role_id", sa.Integer))
    role_permissions = sa.table("role_permissions", sa.column("role_id", sa.Integer), sa.column("permission_id", sa.Integer))
    op.bulk_insert(roles, [{"name": "user"}, {"name": "admin"}])
    op.bulk_insert(permissions, [
        {"code": "users:read"},
        {"code": "groups:read"},
        {"code": "groups:manage"},
    ])
    bind = op.get_bind()
    role_ids = dict(bind.execute(sa.select(roles.c.name, roles.c.id)).all())
    permission_ids = dict(bind.execute(sa.select(permissions.c.code, permissions.c.id)).all())
    bind.execute(sa.insert(user_roles).from_select(
        [user_roles.c.user_id, user_roles.c.role_id],
        sa.select(sa.table("users", sa.column("id", sa.Integer)).c.id, sa.literal(role_ids["user"]))
    ))
    bind.execute(sa.insert(role_permissions), [
        {"role_id": role_ids["admin"], "permission_id": permission_ids[code]}
        for code in ("users:read", "groups:read", "groups:manage")
    ])


def downgrade() -> None:
    op.drop_index("ix_admin_audit_logs_actor_user_id", table_name="admin_audit_logs")
    op.drop_table("admin_audit_logs")
    op.drop_table("role_permissions")
    op.drop_table("user_roles")
    op.drop_table("permissions")
    op.drop_table("roles")
