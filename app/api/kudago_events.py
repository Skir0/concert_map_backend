import logging
import time

from fastapi import APIRouter, HTTPException, Query
import httpx

from app.services.kudago import KudaGoService


router = APIRouter(
    prefix="/api/kudago/events",
    tags=["KudaGo Events"],
)
logger = logging.getLogger(__name__)

kudago_service = KudaGoService()


@router.get("/")
async def get_events(
    city: str | None = Query(
        default=None,
        description="Код города KudaGo, например msk",
    ),
    page: int = Query(
        default=1,
        ge=1,
    ),
    page_size: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
):
    """Проксирует запрос страницы событий в KudaGo."""
    started = time.monotonic()
    logger.info(
        "GET /api/kudago/events/ request: city=%r page=%s page_size=%s",
        city,
        page,
        page_size,
    )
    try:
        events = await kudago_service.get_events(
            city=city,
            page=page,
            page_size=page_size,
        )
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "GET /api/kudago/events/ failed: HTTP %s",
            exc.response.status_code,
        )
        raise HTTPException(
            status_code=exc.response.status_code,
            detail="KudaGo API returned an error",
        ) from exc
    except httpx.RequestError as exc:
        logger.warning(
            "GET /api/kudago/events/ failed: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail="KudaGo API is unavailable",
        ) from exc

    logger.info(
        "GET /api/kudago/events/ completed: count=%s duration=%.3fs",
        len(events),
        time.monotonic() - started,
    )
    return events


@router.get("/{event_id}")
async def get_event(
    event_id: int,
):
    """Проксирует запрос одного события в KudaGo."""
    logger.info("GET /api/kudago/events/%s request", event_id)
    try:
        event = await kudago_service.get_event(
            event_id
        )

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            logger.warning(
                "GET /api/kudago/events/%s not found",
                event_id,
            )
            raise HTTPException(
                status_code=404,
                detail="Event not found",
            ) from exc

        logger.warning(
            "GET /api/kudago/events/%s failed: HTTP %s",
            event_id,
            exc.response.status_code,
        )
        raise HTTPException(
            status_code=exc.response.status_code,
            detail="KudaGo API returned an error",
        ) from exc
    except httpx.RequestError as exc:
        logger.warning(
            "GET /api/kudago/events/%s failed: %s",
            event_id,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail="KudaGo API is unavailable",
        ) from exc

    logger.info("GET /api/kudago/events/%s completed", event_id)
    return event
