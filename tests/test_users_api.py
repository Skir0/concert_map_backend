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
    assert (await client.delete(f"/api/users/{user_id}")).status_code == 403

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


@pytest.mark.asyncio
async def test_admin_can_update_user_roles(database_client):
    client, sessions = database_client

    async with sessions.begin() as session:
        admin_role = Role(name="admin")
        user_role = Role(name="user")
        event_admin_role = Role(name="event-admin")
        admin = User(
            name="Admin",
            email="admin@example.com",
            virify=True,
            password_hash=password_hasher.hash("admin-test-password"),
            roles=[admin_role],
        )
        other_admin = User(
            name="Other Admin",
            email="other-admin@example.com",
            virify=True,
            password_hash=password_hasher.hash("other-admin-password"),
            roles=[admin_role],
        )
        target = User(
            name="Target",
            email="target@example.com",
            virify=True,
            password_hash=password_hasher.hash("target-test-password"),
            roles=[user_role],
        )
        session.add_all([admin_role, user_role, event_admin_role, admin, other_admin, target])
        await session.flush()
        admin_id = admin.id
        other_admin_id = other_admin.id
        target_id = target.id

    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, create_access_token(admin_id))

    users_response = await client.get("/api/admin/users")
    assert users_response.status_code == 200
    users_by_id = {item["id"]: item for item in users_response.json()}
    assert {role["name"] for role in users_by_id[admin_id]["roles"]} == {"admin"}
    assert {role["name"] for role in users_by_id[other_admin_id]["roles"]} == {"admin"}
    assert {role["name"] for role in users_by_id[target_id]["roles"]} == {"user"}

    other_admin_response = await client.patch(
        f"/api/admin/users/{other_admin_id}/roles",
        json={"role": "user"},
    )
    assert other_admin_response.status_code == 200
    assert other_admin_response.json() == {"user_id": other_admin_id, "role": "user"}

    response = await client.patch(
        f"/api/admin/users/{target_id}/roles",
        json={"role": "event-admin"},
    )
    assert response.status_code == 200
    assert response.json() == {"user_id": target_id, "role": "event-admin"}

    async with sessions() as session:
        other_admin_db = await session.get(User, other_admin_id)
        assert other_admin_db is not None
        await session.refresh(other_admin_db, ["roles"])
        assert sorted(role.name for role in other_admin_db.roles) == ["user"]

        target_db = await session.get(User, target_id)
        assert target_db is not None
        await session.refresh(target_db, ["roles"])
        assert sorted(role.name for role in target_db.roles) == ["event-admin"]


@pytest.mark.asyncio
async def test_non_admin_cannot_update_user_roles(database_client):
    client, sessions = database_client

    async with sessions.begin() as session:
        user_role = Role(name="user")
        actor = User(
            name="Actor",
            email="actor@example.com",
            virify=True,
            password_hash=password_hasher.hash("actor-test-password"),
            roles=[user_role],
        )
        target = User(
            name="Target",
            email="target2@example.com",
            virify=True,
            password_hash=password_hasher.hash("target2-test-password"),
            roles=[user_role],
        )
        session.add_all([user_role, actor, target])
        await session.flush()
        actor_id = actor.id
        target_id = target.id

    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, create_access_token(actor_id))
    response = await client.patch(
        f"/api/admin/users/{target_id}/roles",
        json={"role": "user"},
    )
    assert response.status_code == 403


