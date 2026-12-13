import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import jwt
import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.main import app
from app.models import User
from app.services.auth import COOKIE_NAME, JWT_ALGORITHM, create_access_token, password_hasher
from app.services.email_verification import serializer


REGISTRATION = {
    "name": "Никита",
    "age": 25,
    "city": "Минск",
    "email": "nikita@example.com",
    "password": "my-test-password",
}


@pytest.mark.asyncio
async def test_register_login_me_logout(database_client):
    client, sessions = database_client
    response = await client.post("/api/auth/register", json=REGISTRATION)
    assert response.status_code == 201
    profile = {
        "id": 1, "virify": False, "avatar_url": None, "roles": [{"id": 1, "name": "user"}],
        **{k: v for k, v in REGISTRATION.items() if k != "password"},
    }
    assert response.json() == profile
    assert COOKIE_NAME not in client.cookies
    async with sessions() as session:
        user = await session.get(User, 1)
        assert user.password_hash != REGISTRATION["password"]
        assert password_hasher.verify(REGISTRATION["password"], user.password_hash)

    response = await client.post("/api/auth/login", json={
        "email": REGISTRATION["email"], "password": REGISTRATION["password"],
    })
    assert response.status_code == 403
    assert COOKIE_NAME not in client.cookies
    assert (await client.get("/api/auth/verify-email", params={"token": serializer.dumps(1)})).status_code == 200
    profile["virify"] = True

    response = await client.post("/api/auth/login", json={
        "email": REGISTRATION["email"], "password": REGISTRATION["password"],
    })
    assert response.status_code == 200
    assert response.json() == profile
    cookie = response.headers["set-cookie"]
    for attribute in ("HttpOnly", "Secure", "SameSite=lax", "Max-Age=3600", "Path=/"):
        assert attribute in cookie
    token = client.cookies[COOKIE_NAME]
    payload = jwt.decode(token, settings.jwt_secret_key.get_secret_value(), algorithms=[JWT_ALGORITHM])
    assert payload["sub"] == "1"
    assert payload["exp"] - payload["iat"] == 3600
    assert (await client.get("/api/auth/me")).json() == profile

    response = await client.post("/api/auth/logout")
    assert response.status_code == 204
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert COOKIE_NAME not in client.cookies
    assert (await client.get("/api/auth/me")).status_code == 401


@pytest.mark.asyncio
async def test_email_normalization_and_duplicate_registration(database_client):
    client, sessions = database_client
    response = await client.post("/api/auth/register", json={
        **REGISTRATION, "email": "  Nikita@EXAMPLE.COM  ", "name": " Никита ", "city": " Минск ",
    })
    assert response.status_code == 201
    assert response.json()["email"] == REGISTRATION["email"]
    assert response.json()["name"] == "Никита"
    assert response.json()["city"] == "Минск"
    assert (await client.post("/api/auth/register", json=REGISTRATION)).status_code == 201
    assert (await client.get("/api/auth/verify-email", params={"token": serializer.dumps(1)})).status_code == 200
    assert (await client.post("/api/auth/register", json=REGISTRATION)).status_code == 409
    response = await client.post("/api/auth/login", json={
        "email": "NIKITA@example.com", "password": REGISTRATION["password"],
    })
    assert response.status_code == 200
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 1


@pytest.mark.asyncio
async def test_concurrent_registration_keeps_one_user(database_client):
    client, sessions = database_client
    responses = await asyncio.gather(*[
        client.post("/api/auth/register", json=REGISTRATION) for _ in range(2)
    ])
    assert [response.status_code for response in responses] == [201, 201]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 1


@pytest.mark.asyncio
async def test_wrong_password_and_unknown_email_have_same_error(database_client):
    client, _ = database_client
    await client.post("/api/auth/register", json=REGISTRATION)
    responses = [await client.post("/api/auth/login", json=data) for data in (
        {"email": REGISTRATION["email"], "password": "wrong-password"},
        {"email": "unknown@example.com", "password": REGISTRATION["password"]},
    )]
    assert [response.status_code for response in responses] == [401, 401]
    assert responses[0].json() == responses[1].json()
    assert all("set-cookie" not in response.headers for response in responses)


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["name", "age", "city", "email", "password"])
async def test_registration_requires_all_fields(field):
    data = {key: value for key, value in REGISTRATION.items() if key != field}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        assert (await client.post("/api/auth/register", json=data)).status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("fields", [
    {"name": "  "}, {"city": "  "}, {"age": 0}, {"age": -1}, {"age": 25.5},
    {"age": True}, {"age": 2147483648}, {"email": "not-an-email"}, {"password": ""},
    {"id": 99}, {"password_hash": "client-hash"}, {"virify": True},
])
async def test_registration_rejects_invalid_fields(fields):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        assert (await client.post("/api/auth/register", json={**REGISTRATION, **fields})).status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path", [
    ("GET", "/api/auth/me"),
    ("POST", "/api/db/groups/"),
    ("POST", "/api/db/groups/1/applications"),
])
async def test_protected_routes_require_cookie(method, path):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        response = await client.request(method, path, json={"event_id": 1})
        assert response.status_code == 401
        response = await client.request(method, path, json={"event_id": 1}, headers={
            "Authorization": f"Bearer {create_access_token(1)}",
        })
        assert response.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("claims", [
    {"sub": "1", "exp": 0},
    {"sub": "1"},
    {"exp": 4102444800},
    {"sub": "invalid", "exp": 4102444800},
    {"sub": "0", "exp": 4102444800},
    {"sub": "-1", "exp": 4102444800},
    {"sub": "2147483648", "exp": 4102444800},
    {"sub": 1, "exp": 4102444800},
    {"sub": "1", "exp": "not-a-time"},
    {"sub": "1", "exp": []},
])
async def test_invalid_claims_return_401(claims):
    token = jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm=JWT_ALGORITHM)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        response = await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}={token}"})
        assert response.status_code == 401


@pytest.mark.asyncio
async def test_invalid_signature_and_algorithm_return_401():
    claims = {"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(minutes=60)}
    tokens = [
        "not-a-jwt",
        jwt.encode(claims, "another-secret-key-with-at-least-32-characters", algorithm=JWT_ALGORITHM),
        jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm="HS384"),
    ]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        for token in tokens:
            response = await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}={token}"})
            assert response.status_code == 401


@pytest.mark.asyncio
async def test_missing_and_legacy_users_cannot_authenticate(database_client):
    client, sessions = database_client
    async with sessions.begin() as session:
        session.add(User(id=1, name="Legacy user"))
    for user_id in (1, 999):
        response = await client.get("/api/auth/me", headers={
            "Cookie": f"{COOKIE_NAME}={create_access_token(user_id)}",
        })
        assert response.status_code == 401


@pytest.mark.asyncio
async def test_local_http_cookie_setting(database_client, monkeypatch):
    client, _ = database_client
    monkeypatch.setattr(settings, "auth_cookie_secure", False)
    await client.post("/api/auth/register", json=REGISTRATION)
    assert (await client.get("/api/auth/verify-email", params={"token": serializer.dumps(1)})).status_code == 200
    response = await client.post("/api/auth/login", json={
        "email": REGISTRATION["email"], "password": REGISTRATION["password"],
    })
    assert response.status_code == 200
    assert "Secure" not in response.headers["set-cookie"]
    assert "HttpOnly" in response.headers["set-cookie"]
