import httpx
import pytest

from app.main import app


pytestmark = pytest.mark.asyncio


async def test_language_preference_is_read_from_cookie():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://test",
    ) as client:
        response = await client.get(
            "/api/preferences/language",
            cookies={"lang": "be"},
        )

    assert response.status_code == 200
    assert response.json() == {"language": "be"}


async def test_language_preference_is_saved_in_a_persistent_cookie():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://test",
    ) as client:
        response = await client.put(
            "/api/preferences/language",
            json={"language": "en"},
        )
        stored = await client.get("/api/preferences/language")

    assert response.status_code == 200
    assert response.json() == {"language": "en"}
    assert "lang=en" in response.headers["set-cookie"]
    assert "httponly" in response.headers["set-cookie"].lower()
    assert stored.json() == {"language": "en"}


async def test_language_preference_rejects_unsupported_language():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://test",
    ) as client:
        response = await client.put(
            "/api/preferences/language",
            json={"language": "fr"},
        )

    assert response.status_code == 422
