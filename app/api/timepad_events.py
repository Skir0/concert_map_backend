import logging
import time

from fastapi import APIRouter, HTTPException, Query
import httpx

from app.services.timepad import TimepadService


router = APIRouter(
    prefix="/api/timepad/events",
    tags=["Timepad Events"],
)
logger = logging.getLogger(__name__)

timepad_service = TimepadService()


@router.get("/")
async def get_events(
    city: str | None = Query(
        default=None,
        description="Название города, например Москва",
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
    """Проксирует запрос страницы событий в Timepad."""
    started = time.monotonic()
    logger.info(
        "GET /api/timepad/events/ request: city=%r page=%s page_size=%s",
        city,
        page,
        page_size,
    )
    try:
        events = await timepad_service.get_events(
            city=city,
            page=page,
            page_size=page_size,
        )
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "GET /api/timepad/events/ failed: HTTP %s",
            exc.response.status_code,
        )
        # Do not pass the upstream status to the client (OWASP API10, A10).
        raise HTTPException(
            status_code=502,
            detail="Timepad API returned an error",
        ) from exc
    except httpx.RequestError as exc:
        logger.warning(
            "GET /api/timepad/events/ failed: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail="Timepad API is unavailable",
        ) from exc

    logger.info(
        "GET /api/timepad/events/ completed: count=%s duration=%.3fs",
        len(events),
        time.monotonic() - started,
    )
    return events


@router.get("/{event_id}")
async def get_event(
    event_id: int,
):
    """Проксирует запрос одного события в Timepad."""
    logger.info("GET /api/timepad/events/%s request", event_id)
    try:
        event = await timepad_service.get_event(
            event_id
        )

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            logger.warning(
                "GET /api/timepad/events/%s not found",
                event_id,
            )
            raise HTTPException(
                status_code=404,
                detail="Event not found",
            ) from exc

        logger.warning(
            "GET /api/timepad/events/%s failed: HTTP %s",
            event_id,
            exc.response.status_code,
        )
        # Do not pass the upstream status to the client (OWASP API10, A10).
        raise HTTPException(
            status_code=502,
            detail="Timepad API returned an error",
        ) from exc
    except httpx.RequestError as exc:
        logger.warning(
            "GET /api/timepad/events/%s failed: %s",
            event_id,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail="Timepad API is unavailable",
        ) from exc

    logger.info("GET /api/timepad/events/%s completed", event_id)
    return event
