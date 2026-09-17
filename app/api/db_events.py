from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import async_session
from app.services.events import EventService


router = APIRouter(
    prefix="/api/db/events",
    tags=["DB Events"],
)


async def get_db():
    async with async_session() as session:
        yield session


@router.get("/")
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


@router.get("/map")
async def get_map_events(
    north: float = Query(...),
    south: float = Query(...),
    east: float = Query(...),
    west: float = Query(...),
    limit: int = Query(100, ge=1, le=500),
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
        limit=limit,
    )

    return events


@router.get("/{event_id}")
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
