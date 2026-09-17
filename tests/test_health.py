import httpx
import pytest

from app.main import app


@pytest.mark.asyncio
async def test_root_and_health_endpoints():
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        root_response = await client.get("/")
        health_response = await client.get("/health")

    assert root_response.status_code == 200
    assert root_response.json() == {
        "service": "ConcertMap API",
        "status": "running",
    }

    assert health_response.status_code == 200
    assert health_response.json() == {
        "status": "ok",
    }
