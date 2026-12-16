import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest
import pytest_asyncio
from fastapi_mail import FastMail
from itsdangerous.timed import TimestampSigner
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_db
from app.main import app
from app.models.user import User
from app.services.auth import COOKIE_NAME, create_access_token
from app.services.email_verification import send_email, send_verification_email, serializer


@pytest_asyncio.fixture
async def verification_client():
    db = AsyncMock(spec=AsyncSession)
    db.get.return_value = User(
        id=1, name="User", age=25, city="Minsk", email="user@example.com",
        password_hash="hash", virify=False, auth_version=0,
    )
    # Пользователя по токену читают через scalar, при подтверждении email — через get.
    db.scalar.return_value = db.get.return_value

    async def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
            yield client, db
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.mark.asyncio
async def test_confirmation_enables_access(verification_client, monkeypatch):
    client, db = verification_client
    user = db.get.return_value
    monkeypatch.setattr("app.api.auth.authenticate_user", AsyncMock(return_value=user))
    credentials = {"email": user.email, "password": "password"}
    response = await client.post("/api/auth/login", json=credentials)
    assert response.status_code == 403
    assert "set-cookie" not in response.headers
    client.cookies.set(COOKIE_NAME, create_access_token(user.id))
    assert (await client.get("/api/auth/me")).status_code == 403

    token = serializer.dumps(user.id)
    assert (await client.get("/api/auth/verify-email", params={"token": token})).status_code == 200
    assert user.virify is True
    db.commit.assert_awaited_once()
    assert (await client.post("/api/auth/login", json=credentials)).status_code == 200
    assert (await client.get("/api/auth/me")).json()["virify"] is True
    assert (await client.get("/api/auth/verify-email", params={"token": token})).status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["invalid", "expired", "missing_user"])
async def test_bad_confirmation_does_not_verify(verification_client, monkeypatch, kind):
    client, db = verification_client
    if kind == "expired":
        with monkeypatch.context() as patch:
            patch.setattr(TimestampSigner, "get_timestamp", lambda self: 1)
            token = serializer.dumps(1)
    elif kind == "missing_user":
        token = serializer.dumps(1)
        db.get.return_value = None
    else:
        token = "invalid-token"
    assert (await client.get("/api/auth/verify-email", params={"token": token})).status_code == 400
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("existing,verified,valid_password,expected", [
    (False, False, True, 201),
    (True, False, True, 201),
    (True, False, False, 409),
    (True, True, True, 409),
])
async def test_registration_and_resend(verification_client, verification_mail, monkeypatch,
                                       existing, verified, valid_password, expected):
    client, db = verification_client
    user = db.get.return_value
    user.virify = verified
    monkeypatch.setattr("app.api.auth.register_user", AsyncMock(return_value=None if existing else user))
    monkeypatch.setattr("app.api.auth.authenticate_user", AsyncMock(return_value=user if valid_password else None))
    response = await client.post("/api/auth/register", json={
        "name": user.name, "age": user.age, "city": user.city,
        "email": user.email, "password": "password",
    })
    assert response.status_code == expected
    if expected == 201:
        verification_mail.assert_awaited_once_with(user)
        assert response.json()["virify"] is False
    else:
        verification_mail.assert_not_awaited()


@pytest.mark.asyncio
async def test_email_contains_signed_confirmation_link(monkeypatch):
    monkeypatch.setattr(settings, "mail_username", "sender@gmail.com")
    monkeypatch.setattr(settings, "base_url", "https://concerts.example/")
    send = AsyncMock()
    monkeypatch.setattr(FastMail, "send_message", send)
    await send_verification_email(User(id=42, email="user@example.com"))
    message = send.await_args.args[0]
    assert [getattr(recipient, "email", recipient) for recipient in message.recipients] == ["user@example.com"]
    assert "https://concerts.example/account/verify-email?token=" in message.body
    token = message.body.split("token=", 1)[1].split()[0]
    assert serializer.loads(token, max_age=3600) == 42


@pytest.mark.asyncio
async def test_email_send_has_a_timeout(monkeypatch):
    monkeypatch.setattr(settings, "mail_username", "sender@gmail.com")
    event = asyncio.Event()

    async def hang(*_args, **_kwargs):
        await event.wait()

    send = AsyncMock(side_effect=hang)
    monkeypatch.setattr(FastMail, "send_message", send)
    original_wait_for = asyncio.wait_for

    async def short_wait_for(awaitable, timeout):
        assert timeout == 15
        return await original_wait_for(awaitable, timeout=0.01)

    monkeypatch.setattr("app.services.email_verification.asyncio.wait_for", short_wait_for)
    with pytest.raises(asyncio.TimeoutError):
        await send_email("user@example.com", "Subject", "Body")
    send.assert_awaited_once()
