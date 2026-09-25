import asyncio
from datetime import datetime, timezone
import logging
from typing import Any

import httpx


BASE_URL = "https://kudago.com/public-api/v1.4"
TIMEOUT = httpx.Timeout(15, connect=5)
logger = logging.getLogger(__name__)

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

    async def get_all_events(
        self,
        city: str = "msk",
        page_size: int = 100,
        start_page: int = 1,
        max_pages: int | None = None,
    ) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        page = start_page

        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            while max_pages is None or page < start_page + max_pages:
                params = {
                    "lang": "ru",
                    "location": city or "msk",
                    "categories": "concert",
                    "actual_since": datetime.now(timezone.utc).isoformat(),
                    "fields": EVENT_FIELDS,
                    "expand": "place,dates,participants",
                    "page": page,
                    "page_size": page_size,
                }
                response = await self._get_with_retries(
                    client, f"{BASE_URL}/events/", params
                )
                response.raise_for_status()
                data = response.json()
                results = data.get("results", [])
                if not isinstance(results, list):
                    raise ValueError("KudaGo returned invalid results")

                events.extend(results)
                if len(results) < page_size:
                    break
                page += 1

        return events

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

        last_response: httpx.Response | None = None
        last_error: httpx.RequestError | None = None

        for attempt in range(attempts):
            try:
                logger.info(
                    "KudaGo request attempt %s/%s: %s",
                    attempt + 1,
                    attempts,
                    url,
                )
                response = await client.get(
                    url,
                    params=params,
                )
                last_response = response
                if response.status_code not in {429, 500, 502, 503, 504}:
                    return response
                if attempt == attempts - 1:
                    return response
            except httpx.RequestError as exc:
                last_error = exc
                logger.warning(
                    "KudaGo request failed on attempt %s/%s: %s: %r",
                    attempt + 1,
                    attempts,
                    type(exc).__name__,
                    exc,
                )

            if attempt < attempts - 1:
                await asyncio.sleep(0.25 * (2**attempt))

        if last_error is None:
            if last_response is not None:
                return last_response
            raise RuntimeError("KudaGo request failed")

        raise last_error