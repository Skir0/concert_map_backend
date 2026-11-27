from datetime import datetime, timezone
from unittest.mock import AsyncMock
import httpx
import pytest
from pydantic import ValidationError, SecretStr
from app.schemas.timepad_event import parse_timepad_event
from app.services.timepad import TimepadService, _make_client
from app.services.event_sync import EventSyncService
from app.core.config import settings


def payload(**changes):
    return dict(id=123, name=' Concert ', starts_at='2027-01-01T19:00:00+03:00', **changes)


def test_mapping_and_missing_optional_fields():
    event = parse_timepad_event(payload(location={'city': 'Москва', 'address': 'Адрес', 'coordinates': [55.75, 37.61]}))
    assert event.name == 'Concert'
    assert event.starts_at == datetime(2027, 1, 1, 16, tzinfo=timezone.utc)
    assert EventSyncService._get_place_values(event) == ('Адрес', 55.75, 37.61)
    assert EventSyncService._get_place_values(parse_timepad_event(payload())) == (None, None, None)


@pytest.mark.parametrize('coordinates', [[], [1], [100, 37], ['bad', 20], [float('nan'), 0], None])
def test_invalid_optional_coordinates_do_not_drop_event(coordinates):
    event = parse_timepad_event(payload(location={'coordinates': coordinates}))
    assert event.location.coordinates is None


def test_naive_date_rejected():
    raw = payload()
    raw['starts_at'] = '2027-01-01T19:00:00'
    with pytest.raises(ValidationError):
        parse_timepad_event(raw)


@pytest.mark.asyncio
async def test_bearer_token(monkeypatch):
    monkeypatch.setattr(settings, 'timepad_token', SecretStr('test-token'))
    async with _make_client() as client:
        assert client.headers['Authorization'] == 'Bearer test-token'


@pytest.mark.asyncio
async def test_retry_after(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr('app.services.timepad.asyncio.sleep', sleep)
    client = AsyncMock()
    client.get.side_effect = [httpx.Response(429, headers={'Retry-After': '7'}), httpx.Response(200)]
    response = await TimepadService._get_with_retries(client, 'https://example.com', {})
    assert response.status_code == 200
    sleep.assert_awaited_once_with(7)


@pytest.mark.asyncio
async def test_pagination_uses_fixed_window_and_concert_filter(monkeypatch):
    calls=[]
    async def request(client, url, params):
        calls.append(params)
        return httpx.Response(200, request=httpx.Request('GET', url), json={'values': [payload()] if params['skip'] == 0 else []})
    monkeypatch.setattr(TimepadService, '_get_with_retries', staticmethod(request))
    monkeypatch.setattr('app.services.timepad.asyncio.sleep', AsyncMock())
    start, end = TimepadService.sync_window(datetime(2027, 1, 1, tzinfo=timezone.utc))
    events = await TimepadService().get_all_events(city='msk',page_size=1,start=start,end=end)
    assert len(events)==1
    assert [c['skip'] for c in calls]==[0,1]
    assert all(c['category_ids']=='460' and c['cities']=='Москва' and c['starts_at_min']==start.isoformat() and c['starts_at_max']==end.isoformat() for c in calls)


@pytest.mark.asyncio
async def test_database_import_is_idempotent_and_updates(database_client):
    from sqlalchemy import select, text
    from app.models.event import Event
    client, sessions = database_client
    start = datetime(2027, 1, 1, tzinfo=timezone.utc)
    end = datetime(2027, 4, 1, tzinfo=timezone.utc)
    raw = payload(location={'city': 'Москва', 'address': 'Клуб', 'coordinates': [55.75, 37.61]}, url='https://example.timepad.ru/event/123/')
    async with sessions() as session:
        # The shared fixture inserts explicit IDs 1 and 2 without advancing the sequence.
        await session.execute(text("SELECT setval(pg_get_serial_sequence('events', 'id'), (SELECT max(id) FROM events))"))
        service = EventSyncService(session)
        result = await service.sync_events([raw], start, end)
        assert result['inserted'] == 1
        event = await session.scalar(select(Event).where(Event.timepad_id == 123))
        local_id = event.id
        assert event.city == 'Москва' and event.latitude == 55.75
        result = await service.sync_events([raw], start, end)
        assert result['unchanged'] == 1 and result['inserted'] == 0
        raw['name'] = 'Updated concert'
        result = await service.sync_events([raw], start, end)
        assert result['updated'] == 1
        assert event.id == local_id
    response = await client.get(f'/api/db/events/{local_id}')
    assert response.status_code == 200
    assert response.json()['timepad_id'] == 123
    assert response.json()['title'] == 'Updated concert'
