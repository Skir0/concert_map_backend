import httpx
import pytest

from app.api import kudago_events
from app.main import app


@pytest.mark.asyncio
async def test_concerts_endpoint_returns_503_when_kudago_is_unavailable(
    monkeypatch,
):
    async def raise_timeout(*args, **kwargs):
        raise httpx.ConnectTimeout("connect timed out")

    monkeypatch.setattr(
        kudago_events.kudago_service,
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
        response = await client.get("/api/kudago/events/")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "KudaGo API is unavailable",
    }
