from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event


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
            .order_by(Event.starts_at)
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
            .where(Event.id == event_id)
        )

        result = await self.db.execute(query)

        return result.scalar_one_or_none()