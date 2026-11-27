from app.schemas.timepad_event import normalize_city, parse_timepad_event
from app.services.event_sync import EventSyncService


def test_city_normalization():
    assert normalize_city("msk") == "Москва"
    assert normalize_city(" spb ") == "Санкт-Петербург"
    assert normalize_city(" Казань ") == "Казань"
    assert normalize_city(None) is None


def test_city_comes_from_location_not_organization_url():
    event = parse_timepad_event({"id": 1, "name": "Concert", "starts_at": "2027-01-01T19:00:00+03:00", "url": "https://organizer.timepad.ru/event/1/", "location": {"city": "Москва"}})
    assert EventSyncService._get_event_city(event) == "Москва"
