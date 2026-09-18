from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import async_session
from app.schemas.db_event import EventListItem, EventMapItem, EventResponse
from app.services.events import EventService


router = APIRouter(
    prefix="/api/db/events",
    tags=["DB Events"],
)


async def get_db():
    async with async_session() as session:
        yield session


@router.get("/", response_model=list[EventListItem])
async def get_events(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    service = EventService(db)

    events = await service.get_events(
        limit=limit,
        offset=offset,
    )

    return events

@router.get("/{event_id}", response_model=EventResponse)
async def get_event(
    event_id: int,
    db: AsyncSession = Depends(get_db),
):
    service = EventService(db)

    event = await service.get_event(event_id)

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Event not found",
        )

    return event
