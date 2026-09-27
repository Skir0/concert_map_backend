"""Integration tests against PostgreSQL, each in its own temporary schema."""
import asyncio
from datetime import datetime, timezone
import os
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.database import Base, get_db
from app.main import app
from app.models import Application, Event, Group, User


@pytest_asyncio.fixture
async def database_client():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a PostgreSQL test database")
    schema = "test_groups_" + uuid4().hex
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
                Event(id=i, kudago_id=100+i, title=f"Concert {i}", starts_at=datetime.now(timezone.utc))
                for i in (1, 2)
            ])

        async def override_db():
            async with sessions() as session:
                yield session

        app.dependency_overrides[get_db] = override_db
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            yield client, sessions
    finally:
        app.dependency_overrides.pop(get_db, None)
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        await admin.dispose()


def user(user_id):
    return {"id": user_id, "nickname": f"user{user_id}", "city": "Минск"}


async def create(client, user_id=1, **filters):
    return await client.post("/api/db/groups/", json={"event_id": 1, "user": user(user_id), **filters})


@pytest.mark.asyncio
async def test_create_and_join_persist_links_and_filters(database_client):
    client, sessions = database_client
    response = await create(client, departure_city="Минск", shared_accommodation=True, average_age="20–30", max_people_count=3)
    assert response.status_code == 201
    group_id = response.json()["group"]["id"]
    response = await client.post(f"/api/db/groups/{group_id}/applications", json={"user": user(2)})
    assert response.status_code == 201
    assert response.json()["group"]["current_people_count"] == 2
    async with sessions() as session:
        group = await session.get(Group, group_id)
        assert (group.departure_city, group.shared_accommodation, group.average_age, group.max_people_count) == ("Минск", True, "20–30", 3)
        applications = (await session.scalars(select(Application).order_by(Application.user_id))).all()
        assert [(a.event_id, a.group_id, a.user_id) for a in applications] == [(1, group_id, 1), (1, group_id, 2)]
        assert (await session.get(User, 2)).nickname == "user2"


@pytest.mark.asyncio
async def test_existing_user_is_reused(database_client):
    client, sessions = database_client
    assert (await create(client)).status_code == 201
    other = await create(client, 2, event_id=2)
    group_id = other.json()["group"]["id"]
    response = await client.post(f"/api/db/groups/{group_id}/applications", json={"user": {"id": 1, "nickname": "different"}})
    assert response.status_code == 201
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 2
        assert (await session.get(User, 1)).nickname == "user1"


@pytest.mark.asyncio
async def test_duplicate_application_rolls_back_group_and_count(database_client):
    client, sessions = database_client
    first = await create(client)
    assert (await create(client)).status_code == 409
    other = await create(client, 2)
    for group_id in (first.json()["group"]["id"], other.json()["group"]["id"]):
        response = await client.post(f"/api/db/groups/{group_id}/applications", json={"user": user(1)})
        assert response.status_code == 409
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Group)) == 2
        assert await session.scalar(select(func.count()).select_from(Application)) == 2
        assert list(await session.scalars(select(Group.current_people_count))) == [1, 1]


@pytest.mark.asyncio
async def test_missing_targets_and_full_group_leave_no_users(database_client):
    client, sessions = database_client
    assert (await create(client, event_id=999)).status_code == 404
    assert (await client.post("/api/db/groups/999/applications", json={"user": user(2)})).status_code == 404
    created = await create(client, max_people_count=1)
    group_id = created.json()["group"]["id"]
    assert (await client.post(f"/api/db/groups/{group_id}/applications", json={"user": user(2)})).status_code == 409
    async with sessions() as session:
        assert await session.get(User, 2) is None
        assert await session.scalar(select(func.count()).select_from(Application)) == 1


@pytest.mark.asyncio
async def test_concurrent_joins_respect_capacity(database_client):
    client, sessions = database_client
    created = await create(client, max_people_count=2)
    group_id = created.json()["group"]["id"]
    responses = await asyncio.gather(*[
        client.post(f"/api/db/groups/{group_id}/applications", json={"user": user(i)})
        for i in (2, 3)
    ])
    assert sorted(r.status_code for r in responses) == [201, 409]
    async with sessions() as session:
        assert (await session.get(Group, group_id)).current_people_count == 2
        assert await session.scalar(select(func.count()).select_from(Application)) == 2
        assert await session.scalar(select(func.count()).select_from(User)) == 2


@pytest.mark.asyncio
async def test_concurrent_creation_reuses_user(database_client):
    client, sessions = database_client
    responses = await asyncio.gather(create(client), create(client, event_id=2))
    assert [r.status_code for r in responses] == [201, 201]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 1
        assert await session.scalar(select(func.count()).select_from(Application)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("fields", [{"max_people_count": 0}, {"event_id": -1}, {"user": {"id": 0, "nickname": "a"}}, {"user": {"id": 1, "nickname": "  "}}, {"current_people_count": 50}])
async def test_invalid_request(fields):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await create(client, **fields)).status_code == 422


@pytest.mark.asyncio
async def test_concurrent_creation_for_same_event_rolls_back_duplicate(database_client):
    client, sessions = database_client
    responses = await asyncio.gather(create(client), create(client))
    assert sorted(r.status_code for r in responses) == [201, 409]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 1
        assert await session.scalar(select(func.count()).select_from(Group)) == 1
        assert await session.scalar(select(func.count()).select_from(Application)) == 1
        assert await session.scalar(select(Group.current_people_count)) == 1


@pytest.mark.asyncio
async def test_concurrent_joins_to_different_groups_for_same_event(database_client):
    client, sessions = database_client
    group_ids = [(await create(client, i)).json()["group"]["id"] for i in (1, 2)]
    responses = await asyncio.gather(*[
        client.post(f"/api/db/groups/{group_id}/applications", json={"user": user(3)})
        for group_id in group_ids
    ])
    assert sorted(r.status_code for r in responses) == [201, 409]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(User)) == 3
        assert await session.scalar(select(func.count()).select_from(Application)) == 3
        assert sorted(await session.scalars(select(Group.current_people_count))) == [1, 2]


@pytest.mark.asyncio
@pytest.mark.parametrize("group_id", [0, -1, 2147483648, "invalid"])
async def test_invalid_group_id(group_id):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"/api/db/groups/{group_id}/applications", json={"user": user(1)})
        assert response.status_code == 422
