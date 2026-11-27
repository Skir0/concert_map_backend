import httpx
import pytest

from app.api import timepad_events
from app.main import app


@pytest.mark.asyncio
async def test_concerts_endpoint_returns_503_when_timepad_is_unavailable(
    monkeypatch,
):
    async def raise_timeout(*args, **kwargs):
        raise httpx.ConnectTimeout("connect timed out")

    monkeypatch.setattr(
        timepad_events.timepad_service,
        "get_events",
        raise_timeout,
    )

    transport = httpx.ASGITransport(
        app=app,
        raise_app_exceptions=False,
    )

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get("/api/timepad/events/")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Timepad API is unavailable",
    }
