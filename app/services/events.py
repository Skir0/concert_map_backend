from calendar import monthrange
from datetime import datetime
import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event

logger = logging.getLogger(__name__)


def add_three_months(value: datetime) -> datetime:
    """Добавляет три календарных месяца без внешних зависимостей."""
    month = value.month + 3
    year = value.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


class EventService:

    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _valid_conditions(
        city: str | None,
        starts_from: datetime | None,
        starts_to: datetime | None,
    ) -> list:
        """Общие условия выборки: валидность события и фильтры."""
        conditions = [
            Event.starts_at.isnot(None),
            func.btrim(Event.title) != "",
        ]
        if city:
            conditions.append(
                func.lower(func.btrim(Event.city))
                == city.strip().lower()
            )
        if starts_from is not None:
            conditions.append(Event.starts_at >= starts_from)
        if starts_to is not None:
            conditions.append(Event.starts_at <= starts_to)
        return conditions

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

        return result.scalars().unique().all()

    async def get_frontend_events(
        self,
        city: str | None = None,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Event]:
        """Возвращает валидные события для фронтенда.

        Валидное событие: непустой title и известная дата начала.
        Город сравнивается без учёта регистра и пробелов по краям.
        """
        conditions = self._valid_conditions(city, starts_from, starts_to)
        query = (
            select(Event)
            .where(*conditions)
            .order_by(Event.starts_at, Event.id)
        )
        if offset:
            query = query.offset(offset)
        if limit is not None:
            query = query.limit(limit)

        logger.info(
            "Event query: city=%r starts_from=%s starts_to=%s "
            "limit=%s offset=%s validity=starts_at_not_null_and_title_not_empty",
            city,
            starts_from.isoformat() if starts_from else None,
            starts_to.isoformat() if starts_to else None,
            limit,
            offset,
        )

        result = await self.db.execute(query)
        events = result.scalars().unique().all()

        logger.info(
            "Event query completed: matched=%s",
            len(events),
        )

        return list(events)

    async def count_frontend_events(
        self,
        city: str | None = None,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
    ) -> int:
        """Считает валидные события по тем же фильтрам (для пагинации)."""
        conditions = self._valid_conditions(city, starts_from, starts_to)
        subquery = select(Event.id).where(*conditions).subquery()
        result = await self.db.execute(
            select(func.count()).select_from(subquery)
        )
        return result.scalar_one()

    async def get_cities(self) -> list[dict[str, object]]:
        """Группирует события по городу и возвращает счётчики."""
        city_expr = func.lower(func.btrim(Event.city))
        query = (
            select(city_expr.label("city"), func.count().label("count"))
            .where(
                Event.city.isnot(None),
                func.btrim(Event.city) != "",
            )
            .group_by(city_expr)
            .order_by(func.count().desc(), city_expr)
        )

        rows = (await self.db.execute(query)).all()

        return [
            {"city": row.city, "count": row.count}
            for row in rows
        ]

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

        return result.scalar_one_or_none()