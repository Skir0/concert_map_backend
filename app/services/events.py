from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.event import Event
from app.models.venue import Venue


class EventService:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_events(
        self,
        limit: int = 20,
        offset: int = 0,
    ):
        query = (
            select(Event)
            .options(
                selectinload(Event.artist),
                selectinload(Event.venue),
            )
            .order_by(Event.start_datetime)
            .limit(limit)
            .offset(offset)
        )

        result = await self.db.execute(query)

        return result.scalars().unique().all()

    async def get_event(
        self,
        event_id: int,
    ):
        query = (
            select(Event)
            .options(
                selectinload(Event.artist),
                selectinload(Event.venue),
            )
            .where(Event.id == event_id)
        )

        result = await self.db.execute(query)

        return result.scalar_one_or_none()

    async def get_map_events(
        self,
        north: float,
        south: float,
        east: float,
        west: float,
        limit: int = 100,
    ):
        now = datetime.now(timezone.utc)

        query = (
            select(Event)
            .join(Event.venue)
            .options(
                selectinload(Event.artist),
                selectinload(Event.venue),
            )
            .where(
                Venue.latitude >= south,
                Venue.latitude <= north,
                Venue.longitude >= west,
                Venue.longitude <= east,
                Event.start_datetime >= now,
            )
            .order_by(Event.start_datetime)
            .limit(limit)
        )

        result = await self.db.execute(query)

        return result.scalars().unique().all()