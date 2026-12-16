from datetime import datetime, timezone

import httpx
import pytest

import app.api.events as events_module
import app.api.sync as sync_module
from app.core.dependencies import require_admin
from app.main import app


@pytest.mark.asyncio
async def test_sync_all_is_deterministic_and_returns_final_result(
    monkeypatch,
):
    created_runs = []

    class FakeSession:
        def add(self, obj):
            obj.id = len(created_runs) + 1
            created_runs.append(obj)

        async def commit(self):
            return None

        async def refresh(self, obj):
            return None

        async def scalar(self, query):
            return None

    fake_session = FakeSession()

    async def fake_get_db():
        yield fake_session

    started_at = datetime(2026, 10, 8, 12, 0, tzinfo=timezone.utc)
    finished_at = datetime(2026, 10, 8, 12, 1, tzinfo=timezone.utc)

    async def fake_run_timepad_sync(sync_id, city, page_size):
        run = created_runs[sync_id - 1]
        run.status = "succeeded"
        run.started_at = started_at
        run.finished_at = finished_at
        run.received = 10
        run.inserted = 5
        run.updated = 3
        run.unchanged = 2
        run.skipped = 1

    monkeypatch.setattr(
        "app.api.sync.run_timepad_sync",
        fake_run_timepad_sync,
    )
    app.dependency_overrides[sync_module.get_db] = fake_get_db
    # Доступ проверяют тесты матрицы доступа; здесь проверяется только запуск.
    app.dependency_overrides[require_admin] = lambda: None

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post("/api/sync/timepad")
    finally:
        app.dependency_overrides.pop(sync_module.get_db, None)
        app.dependency_overrides.pop(require_admin, None)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "succeeded"
    assert body["scope"] == "all"
    assert body["city"] is None
    assert body["received"] == 10
    assert body["inserted"] == 5
    assert body["updated"] == 3
    assert body["unchanged"] == 2
    assert body["skipped"] == 1
    assert body["started_at"] is not None
    assert body["finished_at"] is not None
    assert body["duration_seconds"] >= 0
    assert body["error"] is None


@pytest.mark.asyncio
async def test_sync_city_runs_deterministically_for_one_city(
    monkeypatch,
):
    created_runs = []
    calls = []

    class FakeSession:
        def add(self, obj):
            obj.id = len(created_runs) + 1
            created_runs.append(obj)

        async def commit(self):
            return None

        async def refresh(self, obj):
            return None

        async def scalar(self, query):
            return None

    fake_session = FakeSession()

    async def fake_get_db():
        yield fake_session

    async def fake_run_timepad_sync(sync_id, city, page_size):
        calls.append(city)
        run = created_runs[sync_id - 1]
        run.status = "succeeded"
        run.started_at = datetime.now(timezone.utc)
        run.finished_at = datetime.now(timezone.utc)

    monkeypatch.setattr(
        "app.api.sync.run_timepad_sync",
        fake_run_timepad_sync,
    )
    app.dependency_overrides[sync_module.get_db] = fake_get_db
    # Доступ проверяют тесты матрицы доступа; здесь проверяется только запуск.
    app.dependency_overrides[require_admin] = lambda: None

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post("/api/sync/timepad/msk")
    finally:
        app.dependency_overrides.pop(sync_module.get_db, None)
        app.dependency_overrides.pop(require_admin, None)

    assert response.status_code == 200
    assert calls == ["Москва"]
    body = response.json()
    assert body["scope"] == "city"
    assert body["city"] == "Москва"
    assert body["status"] == "succeeded"


@pytest.mark.asyncio
async def test_sync_returns_502_when_sync_fails(monkeypatch):
    created_runs = []

    class FakeSession:
        def add(self, obj):
            obj.id = len(created_runs) + 1
            created_runs.append(obj)

        async def commit(self):
            return None

        async def refresh(self, obj):
            return None

        async def scalar(self, query):
            return None

    fake_session = FakeSession()

    async def fake_get_db():
        yield fake_session

    async def fake_run_timepad_sync(sync_id, city, page_size):
        run = created_runs[sync_id - 1]
        run.status = "failed"
        run.error = "TimeoutException: Timepad did not respond"
        run.started_at = datetime.now(timezone.utc)
        run.finished_at = datetime.now(timezone.utc)

    monkeypatch.setattr(
        "app.api.sync.run_timepad_sync",
        fake_run_timepad_sync,
    )
    app.dependency_overrides[sync_module.get_db] = fake_get_db
    # Доступ проверяют тесты матрицы доступа; здесь проверяется только запуск.
    app.dependency_overrides[require_admin] = lambda: None

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post("/api/sync/timepad")
    finally:
        app.dependency_overrides.pop(sync_module.get_db, None)
        app.dependency_overrides.pop(require_admin, None)

    assert response.status_code == 502
    body = response.json()
    assert body["status"] == "failed"
    assert "TimeoutException" in body["error"]


@pytest.mark.asyncio
async def test_events_endpoint_returns_all_valid_events_with_readable_dates(
    monkeypatch,
):
    from app.models.event import Event

    captured = {}

    async def fake_get_frontend_events(
        self,
        city=None,
        starts_from=None,
        starts_to=None,
        limit=None,
        offset=0,
    ):
        captured["city"] = city
        captured["starts_from"] = starts_from
        captured["starts_to"] = starts_to
        return [
            Event(
                id=1,
                timepad_id=100,
                title="Concert",
                artist_name="Artist",
                starts_at=datetime(
                    2026,
                    10,
                    8,
                    19,
                    0,
                    tzinfo=timezone.utc,
                ),
                place_name="Arena",
                city="msk",
                latitude=55.75,
                longitude=37.61,
                event_url="https://example.com",
            ),
        ]

    monkeypatch.setattr(
        events_module.EventService,
        "get_frontend_events",
        fake_get_frontend_events,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/api/events",
            params={
                "city": "msk",
                "date_from": "2026-10-01",
                "date_to": "31.12.2026",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    event = body["events"][0]
    assert event["starts_at"] == "08.10.2026 19:00"
    assert event["title"] == "Concert"
    assert event["city"] == "msk"

    assert captured["city"] == "msk"
    assert captured["starts_from"] == datetime(
        2026,
        10,
        1,
        tzinfo=timezone.utc,
    )
    assert captured["starts_to"] == datetime(
        2026,
        12,
        31,
        23,
        59,
        59,
        999999,
        tzinfo=timezone.utc,
    )


@pytest.mark.asyncio
async def test_events_endpoint_rejects_inverted_date_range():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/api/events",
            params={
                "date_from": "2026-12-31",
                "date_to": "2026-10-01",
            },
        )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_events_endpoint_rejects_invalid_date():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/api/events",
            params={"date_from": "not-a-date"},
        )

    assert response.status_code == 422
