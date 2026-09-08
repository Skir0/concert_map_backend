from datetime import datetime, timezone
from typing import Optional

import httpx


BASE_URL = "https://kudago.com/public-api/v1.4"


class KudaGoService:

    async def get_events(
        self,
        city: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ):
        params = {
            "lang": "ru",
            "page": page,
            "page_size": page_size,
            "actual_since": int(datetime.now(timezone.utc).timestamp()),
            "categories": "concert",
            "expand": "place,participants",
        }

        if city:
            params["location"] = city

        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{BASE_URL}/events/",
                params=params,
            )

            response.raise_for_status()

            return response.json()

    async def get_event(self, event_id: int):
        params = {
            "lang": "ru",
            "expand": "place,participants",
        }

        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{BASE_URL}/events/{event_id}/",
                params=params,
            )

            response.raise_for_status()

            return response.json()

    async def get_cities(self):
        params = {
            "lang": "ru",
            "fields": "slug,name,timezone,coords",
        }

        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{BASE_URL}/locations/",
                params=params,
            )

            response.raise_for_status()

            return response.json()