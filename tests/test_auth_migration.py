from importlib import import_module

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from sqlalchemy import inspect, INTEGER, text
from sqlalchemy.exc import DBAPIError


migration = import_module("migrations.versions.e3f4a5b6c7d8_add_cookie_auth")


def run_migration(connection, direction):
    with Operations.context(MigrationContext.configure(connection)):
        getattr(migration, direction)()


@pytest.mark.asyncio
async def test_migration_preserves_users_links_and_allocates_new_ids(database_client):
    _, sessions = database_client
    async with sessions.begin() as session:
        connection = await session.connection()
        await connection.run_sync(run_migration, "downgrade")
        await session.execute(text("INSERT INTO users (id, nickname, city, experience_points) VALUES (42, 'Legacy', 'Минск', 0)"))
        await session.execute(text("INSERT INTO applications (event_id, user_id) VALUES (1, 42)"))
        await connection.run_sync(run_migration, "upgrade")
        user = (await session.execute(text("SELECT * FROM users WHERE id = 42"))).mappings().one()
        assert user["name"] == "Legacy"
        assert user["city"] == "Минск"
        assert user["email"] is None
        assert user["password_hash"] is None
        assert user["age"] is None
        assert "nickname" not in user and "telegram_url" not in user
        assert await session.scalar(text("SELECT user_id FROM applications")) == 42
        assert await session.scalar(text("""
            INSERT INTO users (name, age, city, email, password_hash, experience_points)
            VALUES ('New', 25, 'Минск', 'new@example.com', 'hash', 0) RETURNING id
        """)) == 43
        columns = await connection.run_sync(lambda c: inspect(c).get_columns("users"))
        assert isinstance(next(c for c in columns if c["name"] == "id")["type"], INTEGER)
        await connection.run_sync(run_migration, "downgrade")
        assert await session.scalar(text("SELECT nickname FROM users WHERE id = 42")) == "Legacy"
        assert await session.scalar(text("SELECT user_id FROM applications")) == 42


@pytest.mark.asyncio
async def test_migration_empty_table_starts_ids_at_one(database_client):
    _, sessions = database_client
    async with sessions.begin() as session:
        connection = await session.connection()
        await connection.run_sync(run_migration, "downgrade")
        await connection.run_sync(run_migration, "upgrade")
        assert await session.scalar(text("INSERT INTO users (name, experience_points) VALUES ('New', 0) RETURNING id")) == 1


@pytest.mark.asyncio
async def test_migration_rejects_incompatible_ids_without_losing_data(database_client):
    _, sessions = database_client
    async with sessions.begin() as session:
        connection = await session.connection()
        await connection.run_sync(run_migration, "downgrade")
        await session.execute(text("INSERT INTO users (id, nickname, experience_points) VALUES (3000000000, 'Legacy', 0)"))
        with pytest.raises(DBAPIError, match="Existing users.id"):
            async with connection.begin_nested():
                await connection.run_sync(run_migration, "upgrade")
        assert await session.scalar(text("SELECT nickname FROM users WHERE id = 3000000000")) == "Legacy"
