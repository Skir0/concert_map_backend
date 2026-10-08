from app.services.event_sync import EventSyncService


def test_city_extracted_from_event_url():
    url = "https://kudago.com/msk/event/some-slug/"

    assert EventSyncService._get_city_from_event_url(url) == "msk"


def test_city_extracted_from_event_url_without_scheme():
    url = "kudago.com/spb/event/some-slug"

    assert EventSyncService._get_city_from_event_url(url) == "spb"


def test_city_not_extracted_from_foreign_url():
    assert (
        EventSyncService._get_city_from_event_url(
            "https://example.com/event/slug"
        )
        is None
    )


def test_city_not_extracted_without_url():
    assert EventSyncService._get_city_from_event_url(None) is None
