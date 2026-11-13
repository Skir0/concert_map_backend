import pytest
import pytest_asyncio

from app.main import app
from app.models import News, User
from app.models.rbac import Role, event_admin_events
from app.services.auth import COOKIE_NAME, create_access_token, password_hasher


def auth_headers(user_id: int) -> dict[str, str]:
    return {"Cookie": f"{COOKIE_NAME}={create_access_token(user_id)}"}


@pytest_asyncio.fixture
async def news_admin_users(database_client):
    client, sessions = database_client
    async with sessions.begin() as session:
        user_role = Role(name="user")
        event_admin_role = Role(name="event-admin")
        admin_role = Role(name="admin")
        session.add_all([user_role, event_admin_role, admin_role])
        await session.flush()

        regular = User(
            name="Regular User",
            email="news-regular@example.com",
            password_hash=password_hasher.hash("password"),
            virify=True,
            roles=[user_role],
        )
        event_admin = User(
            name="Event Admin",
            email="news-event-admin@example.com",
            password_hash=password_hasher.hash("password"),
            virify=True,
            roles=[event_admin_role],
        )
        admin = User(
            name="Global Admin",
            email="news-global-admin@example.com",
            password_hash=password_hasher.hash("password"),
            virify=True,
            roles=[admin_role],
        )
        session.add_all([regular, event_admin, admin])
        await session.flush()
        await session.execute(
            event_admin_events.insert().values(
                user_id=event_admin.id,
                event_id=1,
            )
        )
        ids = {
            "regular": regular.id,
            "event_admin": event_admin.id,
            "admin": admin.id,
        }
    return client, sessions, ids


@pytest.mark.asyncio
async def test_event_admin_news_crud_is_limited_to_assigned_event(news_admin_users):
    client, sessions, ids = news_admin_users

    response = await client.post(
        "/api/event-admin/events/1/news",
        json={"title": "Event update", "url": "https://example.com/update"},
        headers=auth_headers(ids["event_admin"]),
    )
    assert response.status_code == 201
    news = response.json()
    assert news["event_id"] == 1
    assert news["event_admin_id"] == ids["event_admin"]

    response = await client.patch(
        f"/api/event-admin/events/1/news/{news['id']}",
        json={"title": "Updated by event admin"},
        headers=auth_headers(ids["event_admin"]),
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Updated by event admin"

    response = await client.post(
        "/api/event-admin/events/2/news",
        json={"title": "Forbidden update"},
        headers=auth_headers(ids["event_admin"]),
    )
    assert response.status_code == 403

    response = await client.post(
        "/api/event-admin/events/1/news",
        json={"title": "Regular user update"},
        headers=auth_headers(ids["regular"]),
    )
    assert response.status_code == 403

    async with sessions.begin() as session:
        stored = await session.get(News, news["id"])
        assert stored is not None
        assert stored.event_admin_id == ids["event_admin"]

    response = await client.delete(
        f"/api/event-admin/events/1/news/{news['id']}",
        headers=auth_headers(ids["event_admin"]),
    )
    assert response.status_code == 204


@pytest.mark.asyncio
async def test_admin_can_update_and_delete_news_for_any_event(news_admin_users):
    client, sessions, ids = news_admin_users

    response = await client.post(
        "/api/event-admin/events/2/news",
        json={"title": "Original"},
        headers=auth_headers(ids["admin"]),
    )
    assert response.status_code == 201
    news = response.json()
    assert news["event_id"] == 2
    assert news["event_admin_id"] == ids["admin"]

    response = await client.patch(
        f"/api/event-admin/events/2/news/{news['id']}",
        json={"title": "Updated", "url": None},
        headers=auth_headers(ids["admin"]),
    )
    assert response.status_code == 200
    assert response.json() == {
        "id": news["id"],
        "title": "Updated",
        "event_id": 2,
        "event_admin_id": ids["admin"],
        "url": None,
    }

    response = await client.delete(
        f"/api/event-admin/events/2/news/{news['id']}",
        headers=auth_headers(ids["admin"]),
    )
    assert response.status_code == 204

    async with sessions.begin() as session:
        assert await session.get(News, news["id"]) is None


@pytest.mark.asyncio
async def test_news_admin_validates_payload_and_news_event(news_admin_users):
    client, _, ids = news_admin_users

    response = await client.post(
        "/api/event-admin/events/1/news",
        json={"title": "   "},
        headers=auth_headers(ids["event_admin"]),
    )
    assert response.status_code == 422

    response = await client.post(
        "/api/event-admin/events/1/news",
        json={"title": "Bad URL", "url": "not-a-url"},
        headers=auth_headers(ids["event_admin"]),
    )
    assert response.status_code == 422

    response = await client.patch(
        "/api/event-admin/events/1/news/999999",
        json={"title": "Missing"},
        headers=auth_headers(ids["event_admin"]),
    )
    assert response.status_code == 404
