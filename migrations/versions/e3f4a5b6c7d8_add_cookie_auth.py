"""Add email/password authentication and user profile fields.

Revision ID: e3f4a5b6c7d8
Revises: d2e3f4a5b6c7
"""

from alembic import op
import sqlalchemy as sa


revision = "e3f4a5b6c7d8"
down_revision = "d2e3f4a5b6c7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Abort without modifying records if old external IDs cannot fit in integer.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM users WHERE id < 1 OR id >= 2147483647) THEN
                RAISE EXCEPTION 'Existing users.id values cannot support integer IDs with automatic allocation';
            END IF;
        END $$;
    """)
    op.drop_constraint("applications_user_id_fkey", "applications", type_="foreignkey")
    op.alter_column("users", "id", existing_type=sa.BigInteger(), type_=sa.Integer())
    op.alter_column("applications", "user_id", existing_type=sa.BigInteger(), type_=sa.Integer())
    op.create_foreign_key("applications_user_id_fkey", "applications", "users", ["user_id"], ["id"])

    # Earlier endpoints accepted explicit IDs, which did not advance the sequence.
    op.execute("CREATE SEQUENCE IF NOT EXISTS users_id_seq OWNED BY users.id")
    op.execute("ALTER TABLE users ALTER COLUMN id SET DEFAULT nextval('users_id_seq')")
    op.execute("SELECT setval('users_id_seq', COALESCE((SELECT MAX(id) FROM users), 0) + 1, false)")

    op.alter_column("users", "nickname", new_column_name="name", existing_type=sa.Text())
    op.drop_column("users", "telegram_url")
    # Preserve legacy profiles without inventing credentials or age values.
    # Registration validates all five fields for every new account.
    op.add_column("users", sa.Column("age", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("email", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("password_hash", sa.Text(), nullable=True))
    op.create_unique_constraint("uq_users_email", "users", ["email"])


def downgrade() -> None:
    op.drop_constraint("uq_users_email", "users", type_="unique")
    op.drop_column("users", "password_hash")
    op.drop_column("users", "email")
    op.drop_column("users", "age")
    op.add_column("users", sa.Column("telegram_url", sa.Text(), nullable=True))
    op.alter_column("users", "name", new_column_name="nickname", existing_type=sa.Text())
    op.drop_constraint("applications_user_id_fkey", "applications", type_="foreignkey")
    op.alter_column("users", "id", existing_type=sa.Integer(), type_=sa.BigInteger())
    op.alter_column("applications", "user_id", existing_type=sa.Integer(), type_=sa.BigInteger())
    op.create_foreign_key("applications_user_id_fkey", "applications", "users", ["user_id"], ["id"])
