import pytest

from app.models import User
from app.models.rbac import Role, event_admin_events
from app.services.auth import COOKIE_NAME, create_access_token, password_hasher


@pytest.mark.asyncio
async def test_admin_router_is_admin_only(database_client):
    client, sessions = database_client

    async with sessions.begin() as session:
        user_role = Role(name="user")
        admin_role = Role(name="admin")
        session.add_all([user_role, admin_role])
        await session.flush()

        regular_user = User(
            name="Regular",
            email="regular@example.com",
            virify=True,
            password_hash=password_hasher.hash("pw"),
            roles=[user_role],
        )
        admin_user = User(
            name="Admin",
            email="admin@example.com",
            virify=True,
            password_hash=password_hasher.hash("pw"),
            roles=[admin_role],
        )
        session.add_all([regular_user, admin_user])
        await session.flush()

        regular_id = regular_user.id
        admin_id = admin_user.id

    client.cookies.clear()
    assert (await client.get("/api/admin/users")).status_code == 401

    client.cookies.set(COOKIE_NAME, create_access_token(regular_id))
    assert (await client.get("/api/admin/users")).status_code == 403

    client.cookies.set(COOKIE_NAME, create_access_token(admin_id))
    response = await client.get("/api/admin/users")
    assert response.status_code == 200
    assert any(item["id"] == admin_id for item in response.json())


@pytest.mark.asyncio
async def test_event_admin_router_allows_event_admin_and_admin(database_client):
    client, sessions = database_client

    async with sessions.begin() as session:
        user_role = Role(name="user")
        admin_role = Role(name="admin")
        event_admin_role = Role(name="event-admin")
        session.add_all([user_role, admin_role, event_admin_role])
        await session.flush()

        regular_user = User(
            name="Regular",
            email="regular2@example.com",
            virify=True,
            password_hash=password_hasher.hash("pw"),
            roles=[user_role],
        )
        scoped_admin = User(
            name="Scoped",
            email="event-admin@example.com",
            virify=True,
            password_hash=password_hasher.hash("pw"),
            roles=[event_admin_role],
        )
        global_admin = User(
            name="Global",
            email="global-admin@example.com",
            virify=True,
            password_hash=password_hasher.hash("pw"),
            roles=[admin_role],
        )
        session.add_all([regular_user, scoped_admin, global_admin])
        await session.flush()

        await session.execute(event_admin_events.insert().values(user_id=scoped_admin.id, event_id=1))

        regular_id = regular_user.id
        scoped_id = scoped_admin.id
        global_id = global_admin.id

    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, create_access_token(regular_id))
    assert (await client.get("/api/event-admin/events")).status_code == 403

    client.cookies.set(COOKIE_NAME, create_access_token(scoped_id))
    scoped_response = await client.get("/api/event-admin/events")
    assert scoped_response.status_code == 200
    assert [item["id"] for item in scoped_response.json()] == [1]

    client.cookies.set(COOKIE_NAME, create_access_token(global_id))
    global_response = await client.get("/api/event-admin/events")
    assert global_response.status_code == 200
    assert [item["id"] for item in global_response.json()] == [1, 2]

    patch_response = await client.patch("/api/event-admin/events/2", json={"title": "Updated by admin"})
    assert patch_response.status_code == 200
    assert patch_response.json()["title"] == "Updated by admin"




