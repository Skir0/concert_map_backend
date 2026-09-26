from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import async_session
from app.schemas.db_event import EventListItem, EventResponse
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
    starts_from: datetime | None = Query(None),
    starts_to: datetime | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    service = EventService(db)

    events = await service.get_events(
        limit=limit,
        offset=offset,
        starts_from=starts_from,
        starts_to=starts_to,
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
