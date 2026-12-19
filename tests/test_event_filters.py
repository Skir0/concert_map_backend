import asyncio
from datetime import datetime, timezone

import httpx
import pytest

import app.api.events as events_module
import app.api.db_events as db_events_module
from app.main import app
from app.models.event import Event


@pytest.mark.asyncio
async def test_events_cities_endpoint_returns_city_counts(monkeypatch):
    async def fake_get_cities(self):
        return [
            {"city": "msk", "count": 378},
            {"city": "spb", "count": 235},
        ]

    monkeypatch.setattr(
        events_module.EventService,
        "get_cities",
        fake_get_cities,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get("/api/events/cities")

    assert response.status_code == 200
    assert response.json() == [
        {"city": "msk", "count": 378},
        {"city": "spb", "count": 235},
    ]


@pytest.mark.asyncio
async def test_events_detail_endpoint_returns_readable_event(monkeypatch):
    async def fake_get_event(self, event_id):
        return Event(
            id=7,
            timepad_id=100,
            title="Concert",
            artist_name="Artist",
            starts_at=datetime(2026, 10, 8, 19, 0, tzinfo=timezone.utc),
            place_name="Arena",
            city="msk",
            latitude=55.75,
            longitude=37.61,
            event_url="https://example.com",
        )

    monkeypatch.setattr(
        events_module.EventService,
        "get_event",
        fake_get_event,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get("/api/events/7")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == 7
    assert body["starts_at"] == "08.10.2026 19:00"


@pytest.mark.asyncio
async def test_events_detail_endpoint_returns_404_for_invalid_event(
    monkeypatch,
):
    async def fake_get_event(self, event_id):
        return Event(
            id=9,
            timepad_id=101,
            title="   ",
            starts_at=None,
        )

    monkeypatch.setattr(
        events_module.EventService,
        "get_event",
        fake_get_event,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get("/api/events/9")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_events_detail_endpoint_returns_404_when_missing(monkeypatch):
    async def fake_get_event(self, event_id):
        return None

    monkeypatch.setattr(
        events_module.EventService,
        "get_event",
        fake_get_event,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get("/api/events/999999")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_event_posts_endpoint_returns_saved_social_posts(monkeypatch):
    published_at = datetime(2026, 10, 29, 18, 30, tzinfo=timezone.utc)
    captured = {}

    async def fake_get_event_posts(self, event_id, limit=50, offset=0):
        captured.update(event_id=event_id, limit=limit, offset=offset)
        return [
            {
                "id": 17,
                "platform": "telegram",
                "title": "Новая публикация артиста",
                "url": "https://t.me/artist/123",
                "published_at": published_at,
            }
        ]

    monkeypatch.setattr(
        db_events_module.EventService,
        "get_event_posts",
        fake_get_event_posts,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/api/db/events/7/posts",
            params={"limit": 10, "offset": 5},
        )

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": 17,
            "platform": "telegram",
            "title": "Новая публикация артиста",
            "url": "https://t.me/artist/123",
            "published_at": "2026-10-29T18:30:00Z",
        }
    ]
    assert captured == {"event_id": 7, "limit": 10, "offset": 5}


def test_social_posts_query_reads_shared_news_table():
    class FakeMappings:
        def all(self):
            return []

    class FakeResult:
        def mappings(self):
            return FakeMappings()

    class FakeSession:
        def __init__(self):
            self.statement = None
            self.parameters = None

        async def execute(self, statement, parameters):
            self.statement = str(statement)
            self.parameters = parameters
            return FakeResult()

    session = FakeSession()
    result = asyncio.run(
        db_events_module.EventService(session).get_event_posts(
            event_id=7,
            limit=12,
            offset=3,
        )
    )

    assert result == []
    assert "FROM news" in session.statement
    assert "FROM social_posts" not in session.statement
    assert session.parameters == {"event_id": 7, "limit": 12, "offset": 3}


@pytest.mark.asyncio
async def test_events_upcoming_passes_window_and_pagination(monkeypatch):
    captured = {}

    async def fake_get_frontend_events(
        self,
        city=None,
        starts_from=None,
        starts_to=None,
        limit=None,
        offset=0,
    ):
        captured["starts_from"] = starts_from
        captured["starts_to"] = starts_to
        captured["limit"] = limit
        captured["offset"] = offset
        return []

    monkeypatch.setattr(
        events_module.EventService,
        "get_frontend_events",
        fake_get_frontend_events,
    )

    async def fake_count_frontend_events(
        self,
        city=None,
        starts_from=None,
        starts_to=None,
    ):
        return 42

    monkeypatch.setattr(
        events_module.EventService,
        "count_frontend_events",
        fake_count_frontend_events,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/api/events/upcoming",
            params={"limit": 10, "offset": 20},
        )

    assert response.status_code == 200
    assert response.json()["count"] == 42
    assert captured["limit"] == 10
    assert captured["offset"] == 20
    assert captured["starts_from"] is not None
    assert captured["starts_to"] is not None
    assert captured["starts_to"] > captured["starts_from"]
