import httpx
import pytest
import pytest_asyncio

from app.main import app
from app.models import User
from app.services.auth import COOKIE_NAME


PROFILE = {
    "name": "Никита",
    "age": 25,
    "city": "Минск",
    "email": "nikita@example.com",
}
PASSWORD = "test-password"


@pytest_asyncio.fixture
async def profile_client(database_client):
    client, sessions = database_client
    response = await client.post("/api/auth/register", json={
        **PROFILE, "password": PASSWORD,
    })
    assert response.status_code == 201
    profile = response.json()
    response = await client.post("/api/auth/login", json={
        "email": PROFILE["email"], "password": PASSWORD,
    })
    assert response.status_code == 200
    return client, sessions, profile


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value,expected", [
    ("name", "  Новое имя  ", "Новое имя"),
    ("age", 30, 30),
    ("city", "  Брест  ", "Брест"),
    ("email", "  NEW@EXAMPLE.COM  ", "new@example.com"),
])
async def test_update_only_current_user_field(profile_client, field, value, expected):
    client, sessions, profile = profile_client
    async with sessions.begin() as session:
        other = User(name="Другой пользователь", email="other@example.com", age=40, city="Москва")
        session.add(other)
    expected_profile = {**profile, field: expected}
    # Repeating the same PATCH keeps the same profile.
    for _ in range(2):
        response = await client.patch(f"/api/users/me/{field}", json={field: value})
        assert response.status_code == 200
        assert response.json() == expected_profile
    assert (await client.get("/api/auth/me")).json() == expected_profile
    async with sessions() as session:
        saved = await session.get(User, profile["id"])
        assert {key: getattr(saved, key) for key in expected_profile} == expected_profile
        untouched = await session.get(User, other.id)
        assert (untouched.name, untouched.age, untouched.city, untouched.email) == (
            "Другой пользователь", 40, "Москва", "other@example.com",
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("field", PROFILE)
async def test_profile_requires_cookie(field):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        for cookies in ({}, {"Cookie": f"{COOKIE_NAME}=invalid-token"}):
            response = await client.patch(
                f"/api/users/me/{field}", json={field: PROFILE[field]}, headers=cookies,
            )
            assert response.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("field", PROFILE)
@pytest.mark.parametrize("invalid_body", ["missing", "null", "extra", "user_id"])
async def test_profile_rejects_invalid_body(profile_client, field, invalid_body):
    client, _, profile = profile_client
    bodies = {
        "missing": {},
        "null": {field: None},
        "extra": {field: PROFILE[field], "password_hash": "client-hash"},
        "user_id": {field: PROFILE[field], "user_id": 999},
    }
    response = await client.patch(f"/api/users/me/{field}", json=bodies[invalid_body])
    assert response.status_code == 422
    assert (await client.get("/api/auth/me")).json() == profile


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [
    ("name", "  "), ("city", "  "), ("email", "not-an-email"),
    ("age", 0), ("age", -1), ("age", 25.5), ("age", True),
    ("age", "25"), ("age", 2147483648),
])
async def test_profile_rejects_invalid_values(profile_client, field, value):
    client, _, profile = profile_client
    response = await client.patch(f"/api/users/me/{field}", json={field: value})
    assert response.status_code == 422
    assert (await client.get("/api/auth/me")).json() == profile


@pytest.mark.asyncio
async def test_email_conflict_preserves_profile(profile_client):
    client, _, profile = profile_client
    response = await client.post("/api/auth/register", json={
        **PROFILE, "email": "other@example.com", "password": PASSWORD,
    })
    assert response.status_code == 201
    response = await client.patch("/api/users/me/email", json={"email": "OTHER@EXAMPLE.COM"})
    assert response.status_code == 409
    assert (await client.get("/api/auth/me")).json() == profile
    # A rejected update must not prevent subsequent updates.
    response = await client.patch("/api/users/me/email", json={"email": "new@example.com"})
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_email_change_updates_login(profile_client):
    client, _, profile = profile_client
    response = await client.patch("/api/users/me/email", json={"email": "new@example.com"})
    assert response.status_code == 200
    await client.post("/api/auth/logout")
    response = await client.post("/api/auth/login", json={
        "email": PROFILE["email"], "password": PASSWORD,
    })
    assert response.status_code == 401
    response = await client.post("/api/auth/login", json={
        "email": "NEW@EXAMPLE.COM", "password": PASSWORD,
    })
    assert response.status_code == 200
    assert response.json() == {**profile, "email": "new@example.com"}
