import httpx
import pytest

from app.services.kudago import BASE_URL, KudaGoService


@pytest.mark.asyncio
async def test_get_events_calls_kudago_events_endpoint(monkeypatch):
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
                "results": [
                    {
                        "id": 1,
                        "title": "Test concert",
                    }
                ],
            },
        )

    monkeypatch.setattr(
        KudaGoService,
        "_get_with_retries",
        staticmethod(fake_get_with_retries),
    )

    events = await KudaGoService().get_events(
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
    assert captured["url"] == f"{BASE_URL}/events/"
    assert "location" not in captured["params"]
    assert "categories" not in captured["params"]
    assert "location" not in captured["params"]
    assert captured["params"]["page"] == 2
    assert captured["params"]["page_size"] == 5
