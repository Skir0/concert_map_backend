from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.event import Event
from app.models.venue import Venue


class EventService:

    def __init__(
        self,
        session: AsyncSession,
    ):
        self.session = session

    async def get_events(
        self,
        city: str | None = None,
        artist_id: int | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int = 20,
        offset: int = 0,
    ):
        query = (
            select(Event)
            .options(
                selectinload(Event.artist),
                selectinload(Event.venue),
            )
            .join(
                Event.venue,
                isouter=True,
            )
            .order_by(
                Event.start_datetime
            )
        )

        if city:
            query = query.where(
                Venue.city.ilike(city)
            )

        if artist_id:
            query = query.where(
                Event.artist_id == artist_id
            )

        if date_from:
            query = query.where(
                Event.start_datetime >= date_from
            )

        if date_to:
            query = query.where(
                Event.start_datetime <= date_to
            )

        result = await self.session.execute(
            query
            .limit(limit)
            .offset(offset)
        )

        return list(
            result.scalars().unique().all()
        )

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

        result = await self.session.execute(
            query
        )

        return result.scalar_one_or_none()

    async def get_map_events(
        self,
        north: float,
        south: float,
        east: float,
        west: float,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int = 100,
    ):
        now = datetime.now(timezone.utc)

        query = (
            select(Event)
            .options(
                selectinload(Event.artist),
                selectinload(Event.venue),
            )
            .join(Event.venue)
            .where(
                Venue.latitude >= south,
                Venue.latitude <= north,
                Venue.longitude >= west,
                Venue.longitude <= east,
                Event.start_datetime >= now,
            )
            .order_by(
                Event.start_datetime
            )
            .limit(limit)
        )

        if date_from:
            query = query.where(
                Event.start_datetime >= date_from
            )

        if date_to:
            query = query.where(
                Event.start_datetime <= date_to
            )

        result = await self.session.execute(
            query
        )

        return list(
            result.scalars().unique().all()
        )