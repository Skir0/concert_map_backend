from calendar import monthrange
from datetime import datetime, timezone
import logging

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event

logger = logging.getLogger(__name__)


class EventService:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_events(
        self,
        limit: int | None = 20,
        offset: int = 0,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
        city: str | None = None,
        title: str | None = None,
        artist: str | None = None,
        place: str | None = None,
    ):
        """Возвращает события с фильтрами, сортировкой и пагинацией."""
        query = select(Event)
        if starts_from is not None:
            query = query.where(Event.starts_at >= starts_from)
        if starts_to is not None:
            query = query.where(Event.starts_at <= starts_to)
        if city:
            query = query.where(Event.city.ilike(f"%{city}%"))
        if title:
            query = query.where(Event.title.ilike(f"%{title}%"))
        if artist:
            query = query.where(Event.artist_name.ilike(f"%{artist}%"))
        if place:
            query = query.where(Event.place_name.ilike(f"%{place}%"))
        query = query.order_by(Event.starts_at, Event.id).offset(offset)
        if limit is not None:
            query = query.limit(limit)

        result = await self.db.execute(query)

        events = result.scalars().unique().all()
        logger.info("Loaded %s events from database (offset=%s, limit=%s)", len(events), offset, limit)
        return events

    async def get_upcoming_events(
        self,
        limit: int | None = None,
        city: str | None = None,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
        title: str | None = None,
        artist: str | None = None,
        place: str | None = None,
    ):
        """Возвращает ближайшие события, ограниченные тремя месяцами."""
        now = datetime.now(timezone.utc)
        starts_from = starts_from or now
        starts_to = starts_to or _add_three_months(now)
        return await self.get_events(
            limit=limit,
            offset=0,
            starts_from=starts_from,
            starts_to=starts_to,
            city=city,
            title=title,
            artist=artist,
            place=place,
        )

    async def get_event(
        self,
        event_id: int,
    ):
        """Возвращает событие по внутреннему идентификатору."""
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


def _add_three_months(value: datetime) -> datetime:
    """Добавляет три календарных месяца без внешних зависимостей."""
    month = value.month + 3
    year = value.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)