import logging

import httpx

from app.core.config import settings


logger = logging.getLogger(__name__)


class GeocodingService:
    async def search(self, query: str, limit: int = 5) -> list[dict]:
        cleaned = " ".join(query.split())
        if not cleaned:
            return []

        params = {
            "q": cleaned,
            "format": "jsonv2",
            "addressdetails": 1,
            "accept-language": "ru",
            "limit": max(1, min(limit, 5)),
        }
        if settings.geocoding_email:
            params["email"] = settings.geocoding_email

        timeout = httpx.Timeout(settings.geocoding_timeout_seconds)
        async with httpx.AsyncClient(
            timeout=timeout,
            headers={
                "User-Agent": "ConcertMap/1.0 (concert location search)",
                "Accept-Language": "ru",
            },
        ) as client:
            response = await client.get(settings.geocoding_url, params=params)
            response.raise_for_status()
            data = response.json()

        if not isinstance(data, list):
            raise ValueError("Geocoding provider returned invalid data")

        results = []
        for item in data:
            try:
                latitude = float(item["lat"])
                longitude = float(item["lon"])
                display_name = str(item["display_name"]).strip()
            except (KeyError, TypeError, ValueError):
                continue
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                continue
            if not display_name:
                continue
            results.append({
                "name": str(item.get("name") or display_name).strip(),
                "display_name": display_name,
                "latitude": latitude,
                "longitude": longitude,
            })
        return results
