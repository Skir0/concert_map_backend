from datetime import datetime, timezone
from typing import Any

import httpx


BASE_URL = "https://kudago.com/public-api/v1.4"
TIMEOUT = httpx.Timeout(20, connect=20)

EVENT_FIELDS = "id,title,dates,place,site_url,participants"


class KudaGoService:

    async def get_events(
        self,
        city: str = "msk",
        page: int = 1,
        page_size: int = 20,
    ) -> list[dict[str, Any]]:

        params = {
            "lang": "ru",
            "location": city or "msk",
            "categories": "concert",
            "actual_since": datetime.now(timezone.utc).isoformat(),

            # Получаем только необходимые поля
            "fields": EVENT_FIELDS,

            # Критически важно:
            # раскрываем place, dates и participants
            "expand": "place,dates,participants",

            "page": page,
            "page_size": page_size,
        }

        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await self._get_with_retries(
                client,
                f"{BASE_URL}/events/",
                params=params,
            )

            response.raise_for_status()

            data = response.json()

        results = data.get("results", [])

        return results if isinstance(results, list) else []

    async def get_event(
        self,
        event_id: int,
    ) -> dict[str, Any]:

        params = {
            "lang": "ru",
            "fields": EVENT_FIELDS,
            "expand": "place,dates,participants",
        }

        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await self._get_with_retries(
                client,
                f"{BASE_URL}/events/{event_id}/",
                params=params,
            )

            response.raise_for_status()

            return response.json()

    @staticmethod
    async def _get_with_retries(
        client: httpx.AsyncClient,
        url: str,
        params: dict[str, Any],
        attempts: int = 3,
    ) -> httpx.Response:

        last_error: httpx.RequestError | None = None

        for _ in range(attempts):
            try:
                return await client.get(
                    url,
                    params=params,
                )
            except httpx.RequestError as exc:
                last_error = exc

        if last_error is None:
            raise RuntimeError("KudaGo request failed")

        raise last_error