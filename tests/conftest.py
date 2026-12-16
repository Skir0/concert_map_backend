import asyncio
from datetime import datetime, timezone
import os
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# Import the application without requiring production database configuration.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://localhost/concerts")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-jwt-secret-not-for-production-1234567890")
os.environ["AUTH_COOKIE_SECURE"] = "true"

from app.db.database import Base, get_db
from app.api.groups import get_telegram_group_service
from app.main import app
from app.models import Event
from app.services.telegram_groups import TelegramGroupResult
from app.services.email_verification import serializer
from app.services.login_limiter import login_limiter


def pytest_sessionstart(session):
    """Fail once and clearly if the configured test database is unreachable."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        return

    async def ping():
        engine = create_async_engine(url)
        try:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        finally:
            await engine.dispose()

    try:
        asyncio.run(ping())
    except Exception as exc:
        # Only the error type: the message could contain the connection URL.
        pytest.exit(
            f"TEST_DATABASE_URL is unreachable ({type(exc).__name__}). "
            "Run `make test`, or `TEST_DATABASE_URL= python -m pytest` to skip database tests.",
            returncode=1,
        )


@pytest.fixture(autouse=True)
def reset_login_limiter():
    login_limiter.reset()
    yield
    login_limiter.reset()


@pytest.fixture
def verification_mail(monkeypatch):
    send = AsyncMock()
    monkeypatch.setattr("app.api.auth.send_verification_email", send)
    return send


@pytest_asyncio.fixture
async def database_client(verification_mail):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a PostgreSQL test database")
    schema = "test_api_" + uuid4().hex
    admin = create_async_engine(url)
    async with admin.begin() as connection:
        await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_async_engine(url, connect_args={"server_settings": {"search_path": schema}})
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with sessions.begin() as session:
            session.add_all([
                Event(id=i, timepad_id=100+i, title=f"Concert {i}", starts_at=datetime.now(timezone.utc))
                for i in (1, 2)
            ])

        async def override_db():
            async with sessions() as session:
                yield session

        app.dependency_overrides[get_db] = override_db
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
            yield client, sessions
    finally:
        app.dependency_overrides.pop(get_db, None)
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        await admin.dispose()


@pytest_asyncio.fixture
async def registered_database_client(database_client):
    client, sessions = database_client

    class TestTelegramGroupService:
        async def create_for_event(self, event, group_id):
            return TelegramGroupResult(
                telegram_chat_id=-100000 - group_id,
                invite_url=f"https://t.me/+group-{group_id}-invite",
            )

    app.dependency_overrides[get_telegram_group_service] = TestTelegramGroupService
    try:
        for user_id in (1, 2, 3):
            response = await client.post("/api/auth/register", json={
                "name": f"user{user_id}", "age": 25, "city": "Минск",
                "email": f"user{user_id}@example.com", "password": "test-password",
            })
            assert response.status_code == 201
            assert response.json()["id"] == user_id
            response = await client.get("/api/auth/verify-email", params={
                "token": serializer.dumps(user_id),
            })
            assert response.status_code == 200
        yield client, sessions
    finally:
        app.dependency_overrides.pop(get_telegram_group_service, None)
