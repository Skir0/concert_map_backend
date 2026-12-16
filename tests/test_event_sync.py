"""Синхронизация только добавляет события: дальше ими владеют администраторы."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.models import Event, ExcludedTimepadEvent, SyncRun, User
from app.models.rbac import Role
from app.services.event_admin import EventAdminService
from app.services.event_sync import EventSyncService

START = datetime(2027, 1, 1, tzinfo=timezone.utc)
END = datetime(2027, 4, 1, tzinfo=timezone.utc)
pytestmark = pytest.mark.asyncio

POINT = {"latitude": 53.9, "longitude": 27.5}


def timepad_event(event_id=500, address="пр-т Победителей, д. 20, офис 3", **location):
    return {
        "id": event_id, "name": "Concert", "starts_at": "2027-02-01T19:00:00+00:00",
        "location": {"city": "Минск", "address": address, **location},
    }


@pytest_asyncio.fixture
async def session(database_client):
    _, sessions = database_client
    async with sessions() as session:
        # Фикстура вставляет события с явными ID и не двигает последовательность.
        await session.execute(text(
            "SELECT setval(pg_get_serial_sequence('events', 'id'), (SELECT max(id) FROM events))"
        ))
        await session.commit()
        yield session


def sync_service(session, results=(POINT,)):
    geocoder = AsyncMock()
    geocoder.search.return_value = list(results)
    return EventSyncService(session, geocoding_service=geocoder), geocoder


async def find(session, timepad_id=500):
    return await session.scalar(
        select(Event).where(Event.timepad_id == timepad_id).execution_options(populate_existing=True)
    )


async def test_new_event_is_geocoded_and_address_formatted(session):
    service, geocoder = sync_service(session)

    counters = await service.sync_events([timepad_event()], START, END)

    assert counters == {"synced": 1, "inserted": 1, "updated": 0, "unchanged": 0, "skipped": 0}
    geocoder.search.assert_awaited_once_with("Минск, проспект Победителей, 20", limit=1)
    event = await find(session)
    assert event.place_name == "проспект Победителей, д. 20"
    assert event.source_address == "пр-т Победителей, д. 20, офис 3"
    assert (event.latitude, event.longitude) == (53.9, 27.5)


async def test_source_coordinates_are_used_without_geocoding(session):
    service, geocoder = sync_service(session)

    await service.sync_events(
        [timepad_event(address="<b>Клуб</b>  Arena", coordinates=[55.7, 37.6])], START, END,
    )

    geocoder.search.assert_not_awaited()
    event = await find(session)
    assert (event.place_name, event.latitude) == ("Клуб Arena", 55.7)


@pytest.mark.parametrize("failure", ["not_found", "unavailable", "unparsed_address"])
async def test_event_without_coordinates_is_not_added_and_retried(session, failure):
    service, geocoder = sync_service(session, results=())
    if failure == "unavailable":
        geocoder.search.side_effect = httpx.ConnectError("offline")
    raw = timepad_event(address="Клуб Arena") if failure == "unparsed_address" else timepad_event()

    counters = await service.sync_events([raw], START, END)

    assert counters["skipped"] == 1 and counters["inserted"] == 0
    assert await find(session) is None
    service, _ = sync_service(session)
    assert (await service.sync_events([timepad_event()], START, END))["inserted"] == 1


async def test_existing_event_is_never_overwritten(session):
    service, _ = sync_service(session)
    await service.sync_events([timepad_event()], START, END)
    event = await find(session)
    event.title, event.place_name = "Правка администратора", "Новое место"
    await session.commit()

    service, geocoder = sync_service(session)
    changed = timepad_event(address="ул. Ленина, 1") | {"name": "Renamed in Timepad"}
    counters = await service.sync_events([changed], START, END)

    assert counters["unchanged"] == 1 and counters["updated"] == 0
    geocoder.search.assert_not_awaited()
    event = await find(session)
    assert (event.title, event.place_name) == ("Правка администратора", "Новое место")


async def test_event_deleted_by_admin_does_not_return(session):
    service, _ = sync_service(session)
    await service.sync_events([timepad_event()], START, END)
    admin = User(name="Admin", email="admin-sync@example.com", roles=[Role(name="admin")])
    session.add(admin)
    await session.commit()

    await EventAdminService(session).delete_event(admin, (await find(session)).id)
    service, geocoder = sync_service(session)
    counters = await service.sync_events([timepad_event()], START, END)

    assert counters["inserted"] == 0 and counters["skipped"] == 1
    geocoder.search.assert_not_awaited()
    assert await find(session) is None
    assert await session.get(ExcludedTimepadEvent, 500) is not None


async def test_only_one_sync_run_can_be_active(session):
    session.add(SyncRun(city="__all__", page_size=100, status="queued"))
    await session.commit()
    session.add(SyncRun(city="Москва", page_size=100, status="running"))
    with pytest.raises(IntegrityError):
        await session.commit()
