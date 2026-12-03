from unittest.mock import AsyncMock, Mock
from datetime import datetime, timezone
import httpx
import pytest
from app.services.address_matching import parse_address, classify_address, AddressMatch
from app.services.geocoding import GeocodingService
from app.services.event_sync import EventSyncService
from app.schemas.timepad_event import parse_timepad_event
from app.models.event import Event
from app.core.config import settings


def candidate(house='27', city='Москва', road='улица Земляной Вал', lat=55.75):
    return dict(latitude=lat, longitude=37.65, name='Place', display_name='Address',
                address=dict(city=city, road=road, house_number=house))


@pytest.mark.parametrize('value, house', [
    ('Земляной вал, дом 27', '27'),
    ('<b>Адрес:</b> ул. Земляной Вал, д. 27, стр. 3', '27с3'),
    ('Клуб «Зал», Земляной Вал ул., 27 корпус 2', '27к2'),
    ('Земляной Вал, 27А/2', '27а/2'),
])
def test_normalization(value, house):
    parsed = parse_address(value, 'Москва')
    assert parsed.complete and parsed.house == house
    assert classify_address(parsed, [candidate(house)]).status == 'matched'


@pytest.mark.parametrize('items,status', [
    ([], 'not_found'), ([candidate()], 'matched'),
    ([candidate('27 с1'), candidate('27 с2')], 'ambiguous'),
    ([candidate(city='Казань')], 'ambiguous'),
    ([candidate(road='другая улица')], 'ambiguous'),
    ([candidate('28')], 'ambiguous'),
    ([candidate(),candidate(lat=55.76)], 'ambiguous'),
    ([candidate(lat=float('nan'))], 'ambiguous'),
])
def test_exact_match_required(items,status):
    result = classify_address(parse_address('Земляной Вал, дом 27', 'Москва'), items)
    assert result.status == status
    if status != 'matched':
        assert result.latitude is None and result.longitude is None


@pytest.mark.parametrize('place,city', [('Клуб 16 тонн','Москва'), ('Земляной Вал, 27',None), ('Земляной Вал, 27, этаж 2','Москва')])
def test_incomplete_addresses_never_match(place,city):
    assert classify_address(parse_address(place,city),[candidate()]).status == 'ambiguous'


@pytest.mark.asyncio
@pytest.mark.parametrize('status',['matched','ambiguous','not_found'])
async def test_sync_only_saves_matched_coordinates(status,monkeypatch):
    session = Mock()
    session.commit = AsyncMock()
    service = EventSyncService(session)
    service._load_existing = AsyncMock(return_value={})
    resolve = AsyncMock(return_value=AddressMatch(status,'query',55.75 if status=='matched' else None,37.65 if status=='matched' else None))
    monkeypatch.setattr(GeocodingService,'resolve',resolve)
    raw = dict(id=1,name='Concert',starts_at='2027-01-02T12:00:00Z',location=dict(address='Земляной Вал, 27',city='Москва'))
    await service.sync_events([raw],datetime(2027,1,1,tzinfo=timezone.utc),datetime(2027,2,1,tzinfo=timezone.utc))
    saved = session.add.call_args.args[0]
    assert saved.latitude == (55.75 if status=='matched' else None)
    assert saved.place_name == 'Земляной Вал, 27'


@pytest.mark.asyncio
async def test_existing_coordinates_kept_only_for_same_address(monkeypatch):
    resolve = AsyncMock(return_value=AddressMatch('not_found','query'))
    monkeypatch.setattr(GeocodingService,'resolve',resolve)
    service = EventSyncService(Mock())
    existing = Event(timepad_id=1,place_name='Земляной Вал, 27',city='Москва',latitude=55.75,longitude=37.65)
    raw = dict(id=1,name='Concert',starts_at='2027-01-02T12:00:00Z',location=dict(address=existing.place_name,city='Москва'))
    payload = parse_timepad_event(raw)
    await service._resolve_locations([payload],{1:existing},None)
    assert payload.location.coordinates == (55.75,37.65)
    resolve.assert_not_awaited()
    raw['location']['address']='Земляной Вал, 28'
    payload = parse_timepad_event(raw)
    await service._resolve_locations([payload],{1:existing},None)
    assert payload.location.coordinates is None
    resolve.assert_awaited_once()


@pytest.mark.asyncio
async def test_geocoding_failure_does_not_abort_sync(monkeypatch):
    monkeypatch.setattr(GeocodingService,'resolve',AsyncMock(side_effect=httpx.ConnectError('offline')))
    payload = parse_timepad_event(dict(id=1,name='Concert',starts_at='2027-01-02T12:00:00Z',location=dict(address='Street, 1',city='City')))
    await EventSyncService(Mock())._resolve_locations([payload],{},None)
    assert payload.location.coordinates is None


def test_persistent_cache_and_request_reservations(tmp_path,monkeypatch):
    monkeypatch.setattr(settings,'geocoding_cache_path',str(tmp_path/'cache.sqlite3'))
    assert GeocodingService._cache('one',5)[0] is None
    assert GeocodingService._cache('two',5)[1] >= 14
    GeocodingService._cache('one',5,[candidate()])
    assert GeocodingService._cache('one',5) == ([candidate()],0)
