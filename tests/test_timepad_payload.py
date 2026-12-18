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
    assert (event.location.address, event.location.coordinates) == ('Адрес', (55.75, 37.61))
    assert parse_timepad_event(payload()).location is None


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


def test_event_name_and_address_are_decoded_from_html_entities():
    raw = payload(location={'address': 'ул.&nbsp;Ленина,&#32;5 <b>вход</b> со двора'})
    raw['name'] = 'Новогодний квартирник &quot;Ындустрии&quot; &amp; друзья'
    event = parse_timepad_event(raw)
    assert event.name == 'Новогодний квартирник "Ындустрии" & друзья'
    assert event.location.address == 'ул. Ленина, 5 вход со двора'
