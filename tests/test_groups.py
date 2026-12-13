"""Integration tests against PostgreSQL, each in its own temporary schema."""
import asyncio

import pytest
from sqlalchemy import func, select

from app.models import Application, Group, User
from app.services.auth import COOKIE_NAME, create_access_token


def auth_headers(user_id):
    return {"Cookie": f"{COOKIE_NAME}={create_access_token(user_id)}"}


async def create(client, user_id=1, **filters):
    return await client.post("/api/db/groups/", json={"event_id": 1, **filters}, headers=auth_headers(user_id))


@pytest.mark.asyncio
async def test_create_and_join_persist_links_and_filters(registered_database_client):
    client, sessions = registered_database_client
    response = await create(client, departure_city="Минск", shared_accommodation=True, average_age="20–30", max_people_count=3)
    assert response.status_code == 201
    group_id = response.json()["group"]["id"]
    assert response.json()["group"]["telegram_invite_url"] == "https://t.me/+group-1-invite"
    response = await client.post(f"/api/db/groups/{group_id}/applications", headers=auth_headers(2))
    assert response.status_code == 201
    assert response.json()["group"]["current_people_count"] == 2
    async with sessions() as session:
        group = await session.get(Group, group_id)
        assert (group.departure_city, group.shared_accommodation, group.average_age, group.max_people_count) == ("Минск", True, "20–30", 3)
        assert group.telegram_chat_id == -100001
        applications = (await session.scalars(select(Application).order_by(Application.user_id))).all()
        assert [(a.event_id, a.group_id, a.user_id) for a in applications] == [(1, group_id, 1), (1, group_id, 2)]
        assert (await session.get(User, 2)).name == "user2"
    groups = await client.get("/api/db/groups/?event_id=1")
    assert groups.status_code == 200
    assert [item["id"] for item in groups.json()] == [group_id]


@pytest.mark.asyncio
async def test_existing_user_is_reused(registered_database_client):
    client, sessions = registered_database_client
    assert (await create(client)).status_code == 201
    other = await create(client, 2, event_id=2)
    group_id = other.json()["group"]["id"]
    response = await client.post(f"/api/db/groups/{group_id}/applications", headers=auth_headers(1))
    assert response.status_code == 201
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 3
        assert (await session.get(User, 1)).name == "user1"


@pytest.mark.asyncio
async def test_duplicate_application_rolls_back_group_and_count(registered_database_client):
    client, sessions = registered_database_client
    first = await create(client)
    assert (await create(client)).status_code == 409
    other = await create(client, 2)
    for group_id in (first.json()["group"]["id"], other.json()["group"]["id"]):
        response = await client.post(f"/api/db/groups/{group_id}/applications", headers=auth_headers(1))
        assert response.status_code == 409
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Group)) == 2
        assert await session.scalar(select(func.count()).select_from(Application)) == 2
        assert list(await session.scalars(select(Group.current_people_count))) == [1, 1]


@pytest.mark.asyncio
async def test_missing_targets_and_full_group_leave_no_applications(registered_database_client):
    client, sessions = registered_database_client
    assert (await create(client, event_id=999)).status_code == 404
    assert (await client.post("/api/db/groups/999/applications", headers=auth_headers(2))).status_code == 404
    created = await create(client, max_people_count=1)
    group_id = created.json()["group"]["id"]
    assert (await client.post(f"/api/db/groups/{group_id}/applications", headers=auth_headers(2))).status_code == 409
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 3
        assert await session.scalar(select(func.count()).select_from(Application)) == 1


@pytest.mark.asyncio
async def test_concurrent_joins_respect_capacity(registered_database_client):
    client, sessions = registered_database_client
    created = await create(client, max_people_count=2)
    group_id = created.json()["group"]["id"]
    responses = await asyncio.gather(*[
        client.post(f"/api/db/groups/{group_id}/applications", headers=auth_headers(i))
        for i in (2, 3)
    ])
    assert sorted(r.status_code for r in responses) == [201, 409]
    async with sessions() as session:
        assert (await session.get(Group, group_id)).current_people_count == 2
        assert await session.scalar(select(func.count()).select_from(Application)) == 2
        assert await session.scalar(select(func.count()).select_from(User)) == 3


@pytest.mark.asyncio
async def test_concurrent_creation_reuses_user(registered_database_client):
    client, sessions = registered_database_client
    responses = await asyncio.gather(create(client), create(client, event_id=2))
    assert [r.status_code for r in responses] == [201, 201]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 3
        assert await session.scalar(select(func.count()).select_from(Application)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("fields", [
    {"max_people_count": 0},
    {"event_id": -1},
    {"user": {"id": 2}},
    {"user_id": 2},
    {"current_people_count": 50},
    {"telegram_invite_url": "https://t.me/+untrusted"},
])
async def test_invalid_request(fields, registered_database_client):
    client, _ = registered_database_client
    response = await client.post(
        "/api/db/groups/", json={"event_id": 1, **fields}, headers=auth_headers(1),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_concurrent_creation_for_same_event_rolls_back_duplicate(registered_database_client):
    client, sessions = registered_database_client
    responses = await asyncio.gather(create(client), create(client))
    assert sorted(r.status_code for r in responses) == [201, 409]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 3
        assert await session.scalar(select(func.count()).select_from(Group)) == 1
        assert await session.scalar(select(func.count()).select_from(Application)) == 1
        assert await session.scalar(select(Group.current_people_count)) == 1


@pytest.mark.asyncio
async def test_concurrent_joins_to_different_groups_for_same_event(registered_database_client):
    client, sessions = registered_database_client
    group_ids = [(await create(client, i)).json()["group"]["id"] for i in (1, 2)]
    responses = await asyncio.gather(*[
        client.post(f"/api/db/groups/{group_id}/applications", headers=auth_headers(3))
        for group_id in group_ids
    ])
    assert sorted(r.status_code for r in responses) == [201, 409]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 3
        assert await session.scalar(select(func.count()).select_from(Application)) == 3
        assert sorted(await session.scalars(select(Group.current_people_count))) == [1, 2]


@pytest.mark.asyncio
@pytest.mark.parametrize("group_id", [0, -1, 2147483648, "invalid"])
async def test_invalid_group_id(group_id, registered_database_client):
    client, _ = registered_database_client
    response = await client.post(f"/api/db/groups/{group_id}/applications", headers=auth_headers(1))
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_join_cannot_impersonate_user_from_body(registered_database_client):
    client, sessions = registered_database_client
    created = await create(client)
    group_id = created.json()["group"]["id"]
    response = await client.post(
        f"/api/db/groups/{group_id}/applications",
        headers=auth_headers(2),
        json={"user": {"id": 3}, "user_id": 3},
    )
    assert response.status_code == 201
    assert response.json()["application"]["user_id"] == 2
    async with sessions() as session:
        assert list(await session.scalars(select(Application.user_id).order_by(Application.user_id))) == [1, 2]


@pytest.mark.asyncio
async def test_invite_link_is_visible_only_to_members_and_admins(registered_database_client):
    """OWASP A01/API3: the Telegram invite link must not bypass join_group."""
    client, sessions = registered_database_client
    group_id = (await create(client, 1, max_people_count=2)).json()["group"]["id"]
    invite = "https://t.me/+group-1-invite"

    def invite_for(response):
        assert response.status_code == 200
        return {item["id"]: item["telegram_invite_url"] for item in response.json()}[group_id]

    # Anonymous visitor and a user who has not joined do not see the link.
    assert invite_for(await client.get("/api/db/groups/?event_id=1")) is None
    assert invite_for(await client.get("/api/db/groups/?event_id=1", headers=auth_headers(2))) is None
    # The member sees it.
    assert invite_for(await client.get("/api/db/groups/?event_id=1", headers=auth_headers(1))) == invite
    # After joining through the API the link becomes visible.
    joined = await client.post(f"/api/db/groups/{group_id}/applications", headers=auth_headers(2))
    assert joined.status_code == 201
    assert joined.json()["group"]["telegram_invite_url"] == invite
    assert invite_for(await client.get("/api/db/groups/?event_id=1", headers=auth_headers(2))) == invite
    # The group is now full, and user 3 still cannot obtain the link.
    assert (await client.post(f"/api/db/groups/{group_id}/applications", headers=auth_headers(3))).status_code == 409
    assert invite_for(await client.get("/api/db/groups/?event_id=1", headers=auth_headers(3))) is None
