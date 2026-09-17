from datetime import datetime, timezone

import httpx


BASE_URL = "https://kudago.com/public-api/v1.4"
TIMEOUT = httpx.Timeout(20, connect=20)


class KudaGoService:

    async def get_events(
            self,
            city: str = "msk",
            page: int = 1,
            page_size: int = 20,
    ) -> list[dict]:
        params = {
            "lang": "ru",
            "location": city or "msk",
            "categories": "concert",
            "actual_since": int(
                datetime.now(timezone.utc).timestamp()
            ),
            "fields": (
                "id,title,dates,place,description,site_url,"
                "images,price,age_restriction,participants"
            ),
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

        return data.get("results", [])

    async def get_event(self, event_id: int):
        params = {
            "lang": "ru",
            "expand": "place,participants",
        }

        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await self._get_with_retries(
                client,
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

        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await self._get_with_retries(
                client,
                f"{BASE_URL}/locations/",
                params=params,
            )

            response.raise_for_status()

            return response.json()

    @staticmethod
    async def _get_with_retries(
        client: httpx.AsyncClient,
        url: str,
        params: dict,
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
