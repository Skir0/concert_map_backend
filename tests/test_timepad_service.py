import httpx
import pytest
from unittest.mock import AsyncMock

from app.services.timepad import BASE_URL, TimepadService


@pytest.mark.asyncio
async def test_get_events_calls_timepad_events_endpoint(monkeypatch):
    captured = {}

    async def fake_get_with_retries(client, url, params):
        captured["url"] = url
        captured["params"] = params

        return httpx.Response(
            200,
            request=httpx.Request(
                "GET",
                url,
                params=params,
            ),
            json={
                "values": [
                    {
                        "id": 1,
                        "title": "Test concert",
                    }
                ],
            },
        )

    monkeypatch.setattr(
        TimepadService,
        "_get_with_retries",
        staticmethod(fake_get_with_retries),
    )

    events = await TimepadService().get_events(
        city=None,
        page=2,
        page_size=5,
    )

    assert events == [
        {
            "id": 1,
            "title": "Test concert",
        }
    ]
    assert captured["url"] == f"{BASE_URL}/events"
    assert "location" not in captured["params"]
    assert "categories" not in captured["params"]
    assert "location" not in captured["params"]
    assert captured["params"]["skip"] == 5
    assert captured["params"]["limit"] == 5


@pytest.mark.asyncio
async def test_get_events_raises_friendly_error_on_403(monkeypatch):
    async def fake_get_with_retries(client, url, params):
        return httpx.Response(
            403,
            request=httpx.Request("GET", url, params=params),
            text="<html><head><title>403 Forbidden</title></head></html>",
        )

    monkeypatch.setattr(
        TimepadService,
        "_get_with_retries",
        staticmethod(fake_get_with_retries),
    )

    with pytest.raises(httpx.HTTPStatusError) as exc:
        await TimepadService().get_events(city=None, page=1, page_size=5)

    assert exc.value.response.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("status,attempts", [(200, 1), (404, 1), (429, 3), (503, 3)])
async def test_retries_only_temporary_errors(status, attempts, monkeypatch):
    client = AsyncMock()
    response = httpx.Response(status, request=httpx.Request("GET", BASE_URL))
    client.get.return_value = response
    monkeypatch.setattr("app.services.timepad.asyncio.sleep", AsyncMock())

    assert await TimepadService._get_with_retries(client, BASE_URL, {}) is response
    assert client.get.await_count == attempts


@pytest.mark.asyncio
async def test_network_failure_is_raised_after_retries(monkeypatch):
    client = AsyncMock()
    client.get.side_effect = httpx.ConnectError("connection failed")
    monkeypatch.setattr("app.services.timepad.asyncio.sleep", AsyncMock())
    with pytest.raises(httpx.ConnectError):
        await TimepadService._get_with_retries(client, BASE_URL, {})
    assert client.get.await_count == 3
