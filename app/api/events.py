from datetime import datetime

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import async_session
from app.schemas.event import (
    EventListItem,
    EventMapItem,
    EventResponse,
)
from app.services.events import EventService


router = APIRouter(
    prefix="/api/events",
    tags=["Events"],
)


async def get_db():
    async with async_session() as session:
        yield session


@router.get(
    "/",
    response_model=list[EventListItem],
)
async def get_events(
    city: str | None = None,
    artist_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
    db: AsyncSession = Depends(get_db),
):
    service = EventService(db)

    return await service.get_events(
        city=city,
        artist_id=artist_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/map",
    response_model=list[EventMapItem],
)
async def get_map_events(
    north: float = Query(
        ...,
        ge=-90,
        le=90,
    ),
    south: float = Query(
        ...,
        ge=-90,
        le=90,
    ),
    east: float = Query(
        ...,
        ge=-180,
        le=180,
    ),
    west: float = Query(
        ...,
        ge=-180,
        le=180,
    ),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
    ),
    db: AsyncSession = Depends(get_db),
):
    if south > north:
        raise HTTPException(
            status_code=400,
            detail="south must be less than north",
        )

    service = EventService(db)

    events = await service.get_map_events(
        north=north,
        south=south,
        east=east,
        west=west,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )

    result = []

    for event in events:
        if not event.venue:
            continue

        if (
            event.venue.latitude is None
            or event.venue.longitude is None
        ):
            continue

        result.append(
            EventMapItem(
                id=event.id,
                title=event.title,
                start_datetime=event.start_datetime,
                artist=event.artist,
                latitude=event.venue.latitude,
                longitude=event.venue.longitude,
            )
        )

    return result


@router.get(
    "/{event_id}",
    response_model=EventResponse,
)
async def get_event(
    event_id: int,
    db: AsyncSession = Depends(get_db),
):
    service = EventService(db)

    event = await service.get_event(
        event_id
    )

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Event not found",
        )

    return event