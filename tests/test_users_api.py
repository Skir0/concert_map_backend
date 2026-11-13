import pytest

from app.models import User
from app.models.rbac import Permission, Role
from app.services.auth import COOKIE_NAME, create_access_token, password_hasher
from app.services.email_verification import serializer


@pytest.mark.asyncio
async def test_user_crud(database_client):
    client, sessions = database_client
    credentials = {"email": "test@example.com", "password": "test-password"}
    create_response = await client.post("/api/auth/register", json={
        "name": "Test User",
        "age": 25,
        "city": "Minsk",
        **credentials,
    })
    assert create_response.status_code == 201
    user = create_response.json()
    assert user["email"] == "test@example.com"

    user_id = user["id"]
    assert (await client.get("/api/auth/verify-email", params={
        "token": serializer.dumps(user_id),
    })).status_code == 200
    user["virify"] = True
    assert (await client.post("/api/auth/login", json=credentials)).status_code == 200
    assert (await client.get("/api/users/count")).json() == {"count": 1}
    assert (await client.get("/api/users")).status_code == 403
    assert (await client.get(f"/api/users/{user_id}")).status_code == 403

    update_response = await client.patch("/api/users/me/city", json={"city": "Brest"})
    assert update_response.status_code == 200
    assert update_response.json()["city"] == "Brest"
    user["city"] = "Brest"
    assert (await client.get("/api/auth/me")).json() == user

    # Collection and individual profiles require the users:read permission.
    async with sessions.begin() as session:
        admin = User(
            name="Admin", email="admin@example.com", virify=True,
            password_hash=password_hasher.hash("admin-test-password"),
            roles=[Role(name="admin", permissions=[Permission(code="users:read")])],
        )
        session.add(admin)
        await session.flush()
        admin_id = admin.id
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, create_access_token(admin_id))
    assert (await client.get(f"/api/users/{user_id}")).json() == user
    assert any(item["id"] == user_id for item in (await client.get("/api/users")).json())

    assert (await client.post("/api/users", json={"name": "Legacy"})).status_code == 405
    assert (await client.patch(f"/api/users/{user_id}", json={"city": "Brest"})).status_code == 405

    assert (await client.delete(f"/api/users/{user_id}")).status_code == 204
    assert (await client.get(f"/api/users/{user_id}")).status_code == 404
