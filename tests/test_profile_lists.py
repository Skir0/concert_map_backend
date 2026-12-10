from datetime import datetime, timezone

import httpx
import pytest

from app.main import app
from app.models import Application, Event, EventSubscription, Group, News
from app.services.auth import COOKIE_NAME, create_access_token


def auth_headers(user_id):
    return {"Cookie": f"{COOKIE_NAME}={create_access_token(user_id)}"}


@pytest.mark.asyncio
@pytest.mark.parametrize("resource", ["events", "groups", "news"])
async def test_profile_lists_require_authentication(resource):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://test",
    ) as client:
        for headers in ({}, {"Cookie": f"{COOKIE_NAME}=invalid-token"}):
            response = await client.get(f"/api/users/me/{resource}", headers=headers)
            assert response.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("resource", ["events", "groups", "news"])
async def test_profile_lists_empty(registered_database_client, resource):
    client, _ = registered_database_client
    response = await client.get(f"/api/users/me/{resource}", headers=auth_headers(1))
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_profile_lists_include_created_and_joined_groups(registered_database_client):
    client, _ = registered_database_client
    groups = []
    for user_id, event_id in ((1, 1), (2, 2)):
        response = await client.post(
            "/api/db/groups/", json={"event_id": event_id}, headers=auth_headers(user_id),
        )
        assert response.status_code == 201
        groups.append(response.json()["group"])
    response = await client.post(
        f"/api/db/groups/{groups[1]['id']}/applications", headers=auth_headers(1),
    )
    assert response.status_code == 201
    groups[1] = response.json()["group"]

    for user_id, expected_groups in ((1, groups), (2, groups[1:]), (3, [])):
        response = await client.get("/api/users/me/groups", headers=auth_headers(user_id))
        assert response.status_code == 200
        assert response.json() == expected_groups
        response = await client.get("/api/users/me/events", headers=auth_headers(user_id))
        assert response.status_code == 200
        assert response.json() == []


@pytest.mark.asyncio
async def test_profile_lists_use_only_current_users_applications(registered_database_client):
    client, sessions = registered_database_client
    async with sessions.begin() as session:
        # Past events and groups without Telegram links still belong in the profile.
        (await session.get(Event, 1)).starts_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
        own_group = Group(event_id=1, current_people_count=2)
        other_group = Group(event_id=2, current_people_count=1)
        session.add_all([own_group, other_group])
        await session.flush()
        session.add_all([
            Application(user_id=1, event_id=1, group_id=own_group.id),
            Application(user_id=2, event_id=1, group_id=own_group.id),
            Application(user_id=2, event_id=2, group_id=other_group.id),
            Application(user_id=3, event_id=2, group_id=None),
            EventSubscription(user_id=1, event_id=1),
            EventSubscription(user_id=2, event_id=1),
            EventSubscription(user_id=2, event_id=2),
            EventSubscription(user_id=3, event_id=2),
        ])

    # A supplied user_id must not override the authenticated identity.
    response = await client.get("/api/users/me/events?user_id=2", headers=auth_headers(1))
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [1]
    assert response.json() == [{
        "id": 1,
        "timepad_id": 101,
        "artist_name": None,
        "title": "Concert 1",
        "starts_at": "2020-01-01T00:00:00Z",
        "place_name": None,
        "city": None,
        "latitude": None,
        "longitude": None,
        "event_url": None,
    }]
    response = await client.get("/api/users/me/groups?user_id=2", headers=auth_headers(1))
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [own_group.id]
    assert response.json()[0]["telegram_invite_url"] is None

    response = await client.get("/api/users/me/events", headers=auth_headers(3))
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [2]
    response = await client.get("/api/users/me/groups", headers=auth_headers(3))
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_profile_lists_order_and_pagination(registered_database_client):
    client, sessions = registered_database_client
    async with sessions.begin() as session:
        (await session.get(Event, 1)).starts_at = datetime(2030, 1, 1, tzinfo=timezone.utc)
        (await session.get(Event, 2)).starts_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
        session.add(Event(id=3, timepad_id=103, title="Same time", starts_at=datetime(2020, 1, 1, tzinfo=timezone.utc)))
        await session.flush()
        for event_id in (1, 2, 3):
            session.add(Group(id=event_id, event_id=event_id, current_people_count=1))
        await session.flush()
        session.add_all([
            Application(user_id=1, event_id=event_id, group_id=event_id)
            for event_id in (1, 2, 3)
        ])
        session.add_all([
            EventSubscription(user_id=1, event_id=event_id)
            for event_id in (1, 2, 3)
        ])

    for resource, expected_ids in (("events", [2, 3, 1]), ("groups", [1, 2, 3])):
        response = await client.get(f"/api/users/me/{resource}", headers=auth_headers(1))
        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == expected_ids
        for skip in range(4):
            response = await client.get(
                f"/api/users/me/{resource}?skip={skip}&limit=1", headers=auth_headers(1),
            )
            assert response.status_code == 200
            assert [item["id"] for item in response.json()] == expected_ids[skip:skip + 1]


@pytest.mark.asyncio
@pytest.mark.parametrize("resource", ["events", "groups", "news"])
@pytest.mark.parametrize("query", ["skip=-1", "limit=0", "limit=101", "skip=abc"])
async def test_profile_lists_reject_invalid_pagination(registered_database_client, resource, query):
    client, _ = registered_database_client
    response = await client.get(f"/api/users/me/{resource}?{query}", headers=auth_headers(1))
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_my_news_uses_current_users_applications_and_sorts_by_event_date(
    registered_database_client,
):
    client, sessions = registered_database_client
    async with sessions.begin() as session:
        (await session.get(Event, 1)).starts_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
        (await session.get(Event, 2)).starts_at = datetime(2030, 1, 1, tzinfo=timezone.utc)
        session.add_all([
            News(id=101, title="Old event update", event_id=1, event_admin_id=2),
            News(id=102, title="Newest event update", event_id=2, url="https://example.com/news"),
            News(id=103, title="Second old event update", event_id=1),
        ])
        await session.flush()
        session.add_all([
            Application(user_id=1, event_id=1),
            Application(user_id=1, event_id=2),
            Application(user_id=2, event_id=1),
            EventSubscription(user_id=1, event_id=1),
            EventSubscription(user_id=1, event_id=2),
        ])

    response = await client.get("/api/users/me/news", headers=auth_headers(1))
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [102, 103, 101]
    assert response.json()[0]["url"] == "https://example.com/news"
    assert response.json()[1]["event_admin_id"] is None

    response = await client.get(
        "/api/users/me/news?skip=1&limit=1",
        headers=auth_headers(1),
    )
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [103]

    response = await client.get(
        "/api/users/me/news?event_id=2",
        headers=auth_headers(1),
    )
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [102]

    response = await client.get("/api/users/me/news", headers=auth_headers(3))
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_event_subscription_controls_personal_news(registered_database_client):
    client, sessions = registered_database_client
    async with sessions.begin() as session:
        session.add(News(id=501, title="Subscribed update", event_id=1))

    status_response = await client.get("/api/events/1/subscription", headers=auth_headers(1))
    assert status_response.status_code == 200
    assert status_response.json() == {"subscribed": False}

    subscribe_response = await client.post("/api/events/1/subscription", headers=auth_headers(1))
    assert subscribe_response.status_code == 201
    assert subscribe_response.json() == {"subscribed": True}

    news_response = await client.get("/api/users/me/news", headers=auth_headers(1))
    assert news_response.status_code == 200
    assert [item["id"] for item in news_response.json()] == [501]

    unsubscribe_response = await client.delete("/api/events/1/subscription", headers=auth_headers(1))
    assert unsubscribe_response.status_code == 204

    status_response = await client.get("/api/events/1/subscription", headers=auth_headers(1))
    assert status_response.json() == {"subscribed": False}

    news_response = await client.get("/api/users/me/news", headers=auth_headers(1))
    assert news_response.json() == []
