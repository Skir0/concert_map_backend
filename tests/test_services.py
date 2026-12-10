from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Application, Event, Group
from app.schemas.timepad_event import parse_timepad_event
from app.schemas.group import CreateGroupRequest
from app.services import telegram_groups
from app.services.event_sync import EventSyncService
from app.services.events import EventService
from app.services.groups import EventNotFound, GroupNotFound, GroupService, MembershipConflict
from app.services.telegram_groups import (
    TelegramGroupService, TelegramGroupServiceError, TelegramGroupServiceNotConfigured,
)

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("case", ["missing", "full", "duplicate", "last_place", "unlimited"])
async def test_join_group(case):
    db = AsyncMock(spec=AsyncSession)
    group = Group(id=1, event_id=2, current_people_count=1,
                  max_people_count=None if case == "unlimited" else 2)
    if case == "full":
        group.current_people_count = 2
    application = Application(id=3)
    db.scalar.side_effect = [None if case == "missing" else group,
                             None if case == "duplicate" else application]
    service = GroupService(db, AsyncMock())
    if case in {"missing", "full", "duplicate"}:
        with pytest.raises(GroupNotFound if case == "missing" else MembershipConflict):
            await service.join_group(1, 5)
        db.commit.assert_not_awaited()
        assert group.current_people_count == (2 if case == "full" else 1)
    else:
        assert await service.join_group(1, 5) == (group, application)
        assert group.current_people_count == 2
        db.commit.assert_awaited_once()


@pytest.mark.parametrize("case", ["missing_event", "duplicate", "telegram_failure"])
async def test_create_group_failure_does_not_commit(case):
    db = AsyncMock(spec=AsyncSession)
    db.get.return_value = None if case == "missing_event" else Event(id=1)
    db.scalar.return_value = None if case == "duplicate" else Application(id=1)
    telegram = AsyncMock()
    telegram.create_for_event.side_effect = TelegramGroupServiceError
    error = {"missing_event": EventNotFound, "duplicate": MembershipConflict,
             "telegram_failure": TelegramGroupServiceError}[case]
    with pytest.raises(error):
        await GroupService(db, telegram).create_group(CreateGroupRequest(event_id=1), 1)
    db.commit.assert_not_awaited()
    if case != "telegram_failure":
        telegram.create_for_event.assert_not_awaited()


@pytest.mark.parametrize("found", [False, True])
async def test_event_lookup_and_group_list(found):
    db = AsyncMock(spec=AsyncSession)
    event = Event(id=1) if found else None
    result = Mock()
    result.scalar_one_or_none.return_value = event
    db.execute.return_value = result
    assert await EventService(db).get_event(1) is event
    groups = [Group(id=1)] if found else []
    result.all.return_value = groups
    db.scalars.return_value = result
    assert await GroupService(db, AsyncMock()).list_groups(1) == groups


@pytest.mark.parametrize("filtered", [False, True])
async def test_event_lists_and_counts(filtered):
    db = AsyncMock(spec=AsyncSession)
    result = Mock()
    events = [Event(id=1)] if filtered else []
    result.scalars.return_value.unique.return_value.all.return_value = events
    db.execute.return_value = result
    service = EventService(db)
    filters = dict(city="msk", starts_from=datetime(2026, 1, 1, tzinfo=timezone.utc),
                   starts_to=datetime(2026, 4, 1, tzinfo=timezone.utc)) if filtered else {}
    for method in (service.get_events, service.get_frontend_events, service.get_upcoming_events):
        assert await method(**filters) == events
        query = db.execute.call_args.args[0]
        assert "ORDER BY events.starts_at, events.id" in str(query)
        if filtered:
            assert "msk" in query.compile().params.values() or "%msk%" in query.compile().params.values()
    db.scalar.return_value = len(events) or None
    assert await service.count_frontend_events(**filters) == len(events)
    result.all.return_value = [("msk", 2)] if filtered else []
    assert await service.get_cities() == ([{"city": "msk", "count": 2}] if filtered else [])


@pytest.mark.parametrize("case", ["empty", "invalid", "outside", "new", "updated", "unchanged", "duplicate"])
async def test_event_sync(case):
    db = AsyncMock(spec=AsyncSession)
    service = EventSyncService(db)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 4, 1, tzinfo=timezone.utc)
    payload = {"id": 10, "name": "Concert", "starts_at": start.isoformat()}
    events = [] if case == "empty" else [{}] if case == "invalid" else [payload]
    if case == "outside":
        payload["starts_at"] = "2025-01-01T00:00:00Z"
    if case == "duplicate":
        events.append(dict(payload))
    existing = Event(timepad_id=10, title="Old" if case == "updated" else "Concert",
                     starts_at=start, city="Москва")
    result = Mock()
    result.scalars.return_value.all.return_value = [existing] if case in {"updated", "unchanged"} else []
    db.execute.return_value = result

    counters = await service.sync_events(events, start, end, "msk")

    synced = int(case in {"new", "updated", "unchanged", "duplicate"})
    assert counters == dict(synced=synced, skipped=int(case in {"invalid", "outside"}),
                            inserted=int(case in {"new", "duplicate"}),
                            updated=int(case == "updated"), unchanged=int(case == "unchanged"))
    db.commit.assert_awaited_once()
    assert db.add.call_count == counters["inserted"]
    if case == "updated":
        assert existing.title == "Concert"


async def test_event_sync_geocodes_address_when_coordinates_are_missing():
    db = AsyncMock(spec=AsyncSession)
    geocoding = AsyncMock()
    geocoding.search.return_value = [{
        "latitude": 53.902,
        "longitude": 27.561,
    }]
    service = EventSyncService(db, geocoding_service=geocoding)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    event = {
        "id": 11,
        "name": "Concert",
        "starts_at": start.isoformat(),
        "location": {
            "city": "Минск",
            "address": "проспект Победителей, 20",
        },
    }
    result = Mock()
    result.scalars.return_value.all.return_value = []
    db.execute.return_value = result

    await service.sync_events([event], start, start, city="Минск")

    geocoding.search.assert_awaited_once_with(
        "Минск, Победителей, 20",
        limit=1,
    )
    inserted = db.add.call_args.args[0]
    assert inserted.place_name == "Победителей, 20"
    assert inserted.latitude == 53.902
    assert inserted.longitude == 27.561


async def test_event_sync_keeps_address_when_geocoding_fails():
    db = AsyncMock(spec=AsyncSession)
    geocoding = AsyncMock()
    geocoding.search.return_value = []
    service = EventSyncService(db, geocoding_service=geocoding)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    event = {
        "id": 12,
        "name": "Concert",
        "starts_at": start.isoformat(),
        "location": {"address": "Неизвестный адрес"},
    }
    result = Mock()
    result.scalars.return_value.all.return_value = []
    db.execute.return_value = result

    await service.sync_events([event], start, start)

    inserted = db.add.call_args.args[0]
    assert inserted.place_name == "Неизвестный адрес"
    assert inserted.latitude is None
    assert inserted.longitude is None


async def test_event_sync_keeps_original_address_when_no_coordinates_found():
    db = AsyncMock(spec=AsyncSession)
    geocoding = AsyncMock()
    geocoding.search.return_value = []
    service = EventSyncService(db, geocoding_service=geocoding)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    event = {
        "id": 13,
        "name": "Concert",
        "starts_at": start.isoformat(),
        "location": {
            "city": "Минск",
            "address": "проспект Победителей, 20",
        },
    }
    result = Mock()
    result.scalars.return_value.all.return_value = []
    db.execute.return_value = result

    await service.sync_events([event], start, start, city="Минск")

    geocoding.search.assert_awaited_once_with("Минск, Победителей, 20", limit=1)
    inserted = db.add.call_args.args[0]
    assert inserted.place_name == "проспект Победителей, 20"
    assert inserted.latitude is None
    assert inserted.longitude is None


@pytest.mark.parametrize(
    ("title", "participants", "expected"),
    [
        ("Tour dates", [{"agent": {"title": "Artist A"}}], None),
        ("Концерт группы «Мумий Тролль»", [], "Мумий Тролль"),
        ("Би-2 — концертная программа", [], "Би-2"),
        ("Вечер живой музыки", [], None),
    ],
)
async def test_artist_name_uses_only_clear_title_patterns(
    title, participants, expected
):
    payload = parse_timepad_event(
        {
            "id": 10,
            "name": title,
            "starts_at": "2026-03-01T19:00:00Z",
            "participants": participants,
        }
    )

    assert EventSyncService._get_artist_name(payload) == expected


@pytest.mark.parametrize("case", ["not_configured", "http_error", "invalid_json", "invalid_payload"])
async def test_telegram_failures(case, monkeypatch):
    monkeypatch.setattr(telegram_groups.settings, "telegram_group_service_url", None)
    monkeypatch.setattr(telegram_groups.settings, "telegram_group_service_token", None)
    service = TelegramGroupService() if case == "not_configured" else TelegramGroupService(
        "https://telegram.example", SecretStr("test-secret"))
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.post.return_value = httpx.Response(
        503 if case == "http_error" else 200,
        request=httpx.Request("POST", "https://telegram.example/internal/groups"),
        content=b"not-json" if case == "invalid_json" else b"{}",
    )
    monkeypatch.setattr(telegram_groups.httpx, "AsyncClient", Mock(return_value=client))
    error = TelegramGroupServiceNotConfigured if case == "not_configured" else TelegramGroupServiceError
    with pytest.raises(error):
        await service.create_for_event(Event(id=1), group_id=1)
    if case == "not_configured":
        client.post.assert_not_awaited()
