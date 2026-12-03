import importlib
from datetime import datetime, timezone

import httpx
import pytest
import pytest_asyncio
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

from app.main import app
from app.services.search import SearchService


@pytest.mark.asyncio
@pytest.mark.parametrize("params", [
    {"q": "   "}, {"sort": "invalid"}, {"order": "invalid"},
    {"type": "user"}, {"limit": 101}, {"offset": -1}, {"author_id": 0},
    {"date_from": "2026-12-03", "date_to": "2026-12-01"},
])
async def test_invalid_search_parameters(params, monkeypatch):
    async def unexpected(*args, **kwargs):
        pytest.fail("Invalid parameters must not reach the database")
    monkeypatch.setattr(SearchService, "search", unexpected)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/search", params=params)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_search_parameters_and_empty_response(monkeypatch):
    captured = {}
    async def fake_search(self, **kwargs):
        captured.update(kwargs)
        return {"items": [], "total": 0, "limit": kwargs["limit"], "offset": kwargs["offset"]}
    monkeypatch.setattr(SearchService, "search", fake_search)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/search", params={"q": " джаз ", "date_from": "2026-12-01", "author_id": 2})
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}
    assert captured["q"] == "джаз"
    assert captured["author_id"] == 2
    assert captured["date_from"] == datetime(2026, 12, 1, tzinfo=timezone.utc)


migration = importlib.import_module("migrations.versions.91f2a3b4c5d6_add_full_text_search")


def migrate(connection, direction):
    with Operations.context(MigrationContext.configure(connection)):
        getattr(migration, direction)()


@pytest_asyncio.fixture
async def search_client(database_client):
    client, sessions = database_client
    async with sessions.begin() as session:
        # Seed before migration to verify that existing records are indexed too.
        await session.execute(text("""
            UPDATE events SET title = 'Концерт джазового оркестра',
                artist_name = 'Квартет', place_name = 'Филармония', city = 'Минск',
                starts_at = '2026-12-10T18:00:00Z' WHERE id = 1
        """))
        await session.execute(text("""
            INSERT INTO news (id, title, event_id, is_global, published_at)
            VALUES (101, 'Джазовый оркестр выступит завтра', 1, false, '2026-12-01T10:00:00Z'),
                   (102, 'Новости фестиваля', NULL, true, NULL)
        """))
        connection = await session.connection()
        await connection.run_sync(migrate, "upgrade")
    yield client, sessions


@pytest.mark.asyncio
async def test_fulltext_morphology_filters_and_paging(search_client):
    client, _ = search_client
    response = await client.get("/api/search", params={"q": "джазовый оркестр", "sort": "date", "order": "asc", "limit": 1})
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert [(item["type"], item["id"]) for item in data["items"]] == [("news", 101)]
    response = await client.get("/api/search", params={"q": "джазовый оркестр", "offset": 99})
    assert response.json()["total"] == 2
    assert response.json()["items"] == []
    response = await client.get("/api/search", params={"q": "джазовый оркестр", "city": "минск", "artist": "варт", "place": "филар", "date_from": "2026-12-05", "type": "event"})
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == 1
    assert response.json()["items"][0]["relevance"] > 0
    response = await client.get("/api/search", params={"q": "джазовый оркестр", "city": "Москва"})
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_all_event_fields_updates_and_no_matches(search_client):
    client, sessions = search_client
    for query in ("квартет", "филармония", "Минск"):
        response = await client.get("/api/search", params={"q": query})
        assert response.json()["total"] == 1
    async with sessions.begin() as session:
        await session.execute(text("UPDATE events SET title = 'Рок фестиваль' WHERE id = 1"))
        await session.execute(text("UPDATE news SET title = 'Рок новости' WHERE id = 101"))
    response = await client.get("/api/search", params={"q": "джазовый оркестр"})
    assert response.json()["total"] == 0
    response = await client.get("/api/search", params={"q": "рок"})
    assert response.json()["total"] == 2
    for query in ("несуществующееслово", "!!!", "и", "' OR 1=1 --"):
        response = await client.get("/api/search", params={"q": query})
        assert response.status_code == 200
        assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_filter_only_global_news_author_and_migration_reversal(search_client):
    client, sessions = search_client
    response = await client.get("/api/search", params={"type": "news", "sort": "title", "order": "asc"})
    assert response.json()["total"] == 2
    assert response.json()["items"][1]["event_id"] is None
    response = await client.get("/api/search", params={"type": "news", "city": "Минск"})
    assert response.json()["total"] == 1
    for kind in ("event", "news"):
        response = await client.get("/api/search", params={"type": kind, "author_id": 999})
        assert response.json()["total"] == 0
    async with sessions.begin() as session:
        connection = await session.connection()
        await connection.run_sync(migrate, "downgrade")
        await connection.run_sync(migrate, "upgrade")
    response = await client.get("/api/search", params={"q": "джаз"})
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_new_records_and_author_filter(search_client):
    client, sessions = search_client
    async with sessions.begin() as session:
        await session.execute(text("INSERT INTO users (id, name, experience_points) VALUES (10, 'Редактор', 0)"))
        await session.execute(text("""
            INSERT INTO events (id, timepad_id, title, starts_at)
            VALUES (20, 120, 'Симфонический концерт', '2026-12-20T18:00:00Z')
        """))
        await session.execute(text("""
            INSERT INTO news (id, title, is_global, event_admin_id)
            VALUES (103, 'Симфонический концерт', true, 10)
        """))
    response = await client.get("/api/search", params={"q": "симфонического концерта", "sort": "title", "order": "asc"})
    assert response.json()["total"] == 2
    assert [item["type"] for item in response.json()["items"]] == ["event", "news"]
    response = await client.get("/api/search", params={"q": "симфонического концерта", "author_id": 10})
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == 103
