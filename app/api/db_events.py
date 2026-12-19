import logging
import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.db_event import EventResponse, SocialPostResponse
from app.services.events import EventService


router = APIRouter(
    prefix="/api/db/events",
    tags=["DB Events"],
)
logger = logging.getLogger(__name__)


@router.get("/", response_model=list[EventResponse])
async def get_events(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    starts_from: datetime | None = Query(None),
    starts_to: datetime | None = Query(None),
    city: str | None = Query(None, min_length=1, max_length=64),
    title: str | None = Query(None, min_length=1, max_length=200),
    artist: str | None = Query(None, min_length=1, max_length=200),
    place: str | None = Query(None, min_length=1, max_length=200),
    db: AsyncSession = Depends(get_db),
):
    """Отдаёт события из локальной БД с фильтрами и пагинацией."""
    started = time.monotonic()
    logger.info(
        "GET /api/db/events/ request: city=%r starts_from=%r starts_to=%r "
        "limit=%s offset=%s",
        city,
        starts_from,
        starts_to,
        limit,
        offset,
    )

    events = await EventService(db).get_events(
        limit=limit,
        offset=offset,
        starts_from=starts_from,
        starts_to=starts_to,
        city=city,
        title=title,
        artist=artist,
        place=place,
    )

    logger.info(
        "GET /api/db/events/ completed: count=%s duration=%.3fs",
        len(events),
        time.monotonic() - started,
    )
    return events


@router.get("/{event_id}", response_model=EventResponse)
async def get_event(
    event_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Отдаёт одно событие из локальной БД."""
    logger.info("GET /api/db/events/%s request", event_id)

    service = EventService(db)

    event = await service.get_event(event_id)

    if event is None:
        logger.warning("GET /api/db/events/%s not found", event_id)
        raise HTTPException(
            status_code=404,
            detail="Event not found",
        )

    logger.info("GET /api/db/events/%s completed", event_id)
    return event


@router.get("/{event_id}/posts", response_model=list[SocialPostResponse])
async def get_event_posts(
    event_id: int,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Отдаёт публикации соцсетей, сохранённые для события."""
    return await EventService(db).get_event_posts(
        event_id=event_id,
        limit=limit,
        offset=offset,
    )
