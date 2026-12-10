from datetime import datetime, timezone

import httpx
import pytest

from app.services.timepad import TimepadService


def test_sync_window_uses_three_calendar_months():
    start = datetime(2026, 1, 31, 12, 0, tzinfo=timezone.utc)

    actual_start, actual_end = TimepadService.sync_window(start)

    assert actual_start == start
    assert actual_end == datetime(2026, 4, 30, 12, 0, tzinfo=timezone.utc)


def test_retention_cutoff_uses_three_calendar_months():
    now = datetime(2026, 5, 31, 12, 0, tzinfo=timezone.utc)

    assert TimepadService.retention_cutoff(now) == datetime(
        2026, 2, 28, 12, 0, tzinfo=timezone.utc
    )


def test_event_params_include_incremental_date_window():
    start = datetime(2026, 9, 30, tzinfo=timezone.utc)
    end = datetime(2026, 12, 30, tzinfo=timezone.utc)

    params = TimepadService._event_params("msk", 2, 50, start, end)

    assert params["starts_at_min"] == start.isoformat()
    assert params["starts_at_max"] == end.isoformat()
    assert params["skip"] == 50
    assert params["limit"] == 50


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
            json={"values": responses.pop(0)},
        )

    monkeypatch.setattr(
        TimepadService,
        "_get_with_retries",
        staticmethod(fake_get_with_retries),
    )

    with caplog.at_level("DEBUG", logger="app.services.timepad"):
        events = await TimepadService().get_all_events(
            city=None,
            page_size=1,
            sync_id=42,
        )

    assert events == [{"id": 1, "title": "First"}]
    assert "Timepad events received: sync_id=42 scope=all page=1 count=1" in caplog.text
    assert "Timepad event received: sync_id=42 scope=all page=1 item=1 id=1" in caplog.text
    assert "Timepad events download completed: sync_id=42 scope=all pages=2 total=1" in caplog.text
