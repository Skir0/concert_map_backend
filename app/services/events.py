from datetime import datetime
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event

logger = logging.getLogger(__name__)


class EventService:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_events(
        self,
        limit: int = 20,
        offset: int = 0,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
    ):
        query = select(Event)
        if starts_from is not None:
            query = query.where(Event.starts_at >= starts_from)
        if starts_to is not None:
            query = query.where(Event.starts_at <= starts_to)
        query = query.order_by(Event.starts_at).limit(limit).offset(offset)

        result = await self.db.execute(query)

        events = result.scalars().unique().all()
        logger.info("Loaded %s events from database (offset=%s, limit=%s)", len(events), offset, limit)
        return events

    async def get_event(
        self,
        event_id: int,
    ):
        query = (
            select(Event)
            .where(Event.id == event_id)
        )

        result = await self.db.execute(query)

        event = result.scalar_one_or_none()
        if event is None:
            logger.info("Event %s not found in database", event_id)
        else:
            logger.info("Loaded event %s from database", event_id)
        return event
