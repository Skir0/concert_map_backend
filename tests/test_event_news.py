import pytest

from app.models import Event, News


@pytest.mark.asyncio
async def test_get_event_news_returns_news_in_descending_id_order(database_client):
    client, sessions = database_client

    async with sessions.begin() as session:
        session.add_all([
            News(id=201, title="Older news", event_id=1, url="https://example.com/older"),
            News(id=203, title="Newer news", event_id=1),
            News(id=202, title="Other event news", event_id=2),
        ])

    response = await client.get("/api/events/1/news")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": 203,
            "title": "Newer news",
            "event_id": 1,
            "is_global": False,
            "event_admin_id": None,
            "url": None,
        },
        {
            "id": 201,
            "title": "Older news",
            "event_id": 1,
            "is_global": False,
            "event_admin_id": None,
            "url": "https://example.com/older",
        },
    ]


@pytest.mark.asyncio
async def test_get_event_news_returns_empty_list_for_event_without_news(database_client):
    client, _ = database_client

    response = await client.get("/api/events/2/news")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_get_event_news_returns_404_for_missing_event(database_client):
    client, _ = database_client

    response = await client.get("/api/events/999999/news")

    assert response.status_code == 404
    assert response.json() == {"detail": "Event not found"}
