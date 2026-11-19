import logging

import httpx
from fastapi import APIRouter, HTTPException, Query

from app.schemas.geocoding import GeocodingSearchResponse
from app.services.geocoding import GeocodingService


router = APIRouter(prefix="/api/geocoding", tags=["Geocoding"])
logger = logging.getLogger(__name__)


@router.get("/search", response_model=GeocodingSearchResponse)
async def search_location(
    query: str = Query(..., min_length=2, max_length=255),
    limit: int = Query(default=5, ge=1, le=5),
):
    try:
        results = await GeocodingService().search(query, limit=limit)
    except httpx.HTTPStatusError as exc:
        logger.warning("Geocoding provider returned HTTP %s", exc.response.status_code)
        raise HTTPException(status_code=502, detail="Geocoding provider returned an error") from exc
    except httpx.RequestError as exc:
        logger.warning("Geocoding provider is unavailable: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Geocoding provider is unavailable") from exc
    except ValueError as exc:
        logger.warning("Geocoding provider returned invalid data")
        raise HTTPException(status_code=502, detail="Geocoding provider returned invalid data") from exc

    return {"query": query.strip(), "results": results}
