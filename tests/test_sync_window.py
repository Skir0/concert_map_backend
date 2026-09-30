from datetime import datetime, timezone

import httpx
import pytest

from app.services.kudago import KudaGoService


def test_sync_window_uses_three_calendar_months():
    start = datetime(2026, 1, 31, 12, 0, tzinfo=timezone.utc)

    actual_start, actual_end = KudaGoService.sync_window(start)

    assert actual_start == start
    assert actual_end == datetime(2026, 4, 30, 12, 0, tzinfo=timezone.utc)


def test_event_params_include_incremental_date_window():
    start = datetime(2026, 9, 30, tzinfo=timezone.utc)
    end = datetime(2026, 12, 30, tzinfo=timezone.utc)

    params = KudaGoService._event_params("msk", 2, 50, start, end)

    assert params["actual_since"] == start.isoformat()
    assert params["actual_until"] == end.isoformat()
    assert params["page"] == 2
    assert params["page_size"] == 50


@pytest.mark.asyncio
async def test_get_all_events_logs_received_events_in_realtime(caplog, monkeypatch):
    responses = [
        [{"id": 1, "title": "First"}],
        [],
    ]

    async def fake_get_with_retries(client, url, params):
        return httpx.Response(
            200,
            request=httpx.Request("GET", url, params=params),
            json={"results": responses.pop(0)},
        )

    monkeypatch.setattr(
        KudaGoService,
        "_get_with_retries",
        staticmethod(fake_get_with_retries),
    )

    with caplog.at_level("DEBUG", logger="app.services.kudago"):
        events = await KudaGoService().get_all_events(
            city=None,
            page_size=1,
            sync_id=42,
        )

    assert events == [{"id": 1, "title": "First"}]
    assert "KudaGo events received: sync_id=42 scope=all page=1 count=1" in caplog.text
    assert "KudaGo event received: sync_id=42 scope=all page=1 item=1 id=1" in caplog.text
    assert "KudaGo events download completed: sync_id=42 scope=all pages=2 total=1" in caplog.text
