from calendar import monthrange
from datetime import datetime, timezone
import logging

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import News
from app.models.event import Event
from app.models.rbac import Role, event_admin_events, user_roles
from app.models.user import User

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
        logger.debug("Listing events: limit=%s offset=%s", limit, offset)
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

    async def list_managed_events(self, user_id: int) -> list[Event]:
        has_global_admin = await self.db.scalar(
            select(Role.id)
            .join(user_roles, user_roles.c.role_id == Role.id)
            .join(User, User.id == user_roles.c.user_id)
            .where(User.id == user_id, Role.name == "admin")
            .limit(1)
        )
        if has_global_admin is not None:
            return (await self.db.scalars(select(Event).order_by(Event.starts_at, Event.id))).all()

        return (
            await self.db.scalars(
                select(Event)
                .join(event_admin_events, event_admin_events.c.event_id == Event.id)
                .where(event_admin_events.c.user_id == user_id)
                .order_by(Event.starts_at, Event.id)
            )
        ).all()

    async def can_manage_event(self, user: User, event_id: int) -> bool:
        has_global_admin = await self.db.scalar(
            select(Role.id)
            .join(user_roles, user_roles.c.role_id == Role.id)
            .join(User, User.id == user_roles.c.user_id)
            .where(User.id == user.id, Role.name == "admin")
            .limit(1)
        )
        if has_global_admin is not None:
            return True

        assignment = await self.db.scalar(
            select(event_admin_events.c.user_id)
            .where(
                event_admin_events.c.user_id == user.id,
                event_admin_events.c.event_id == event_id,
            )
            .limit(1)
        )
        return assignment is not None

    async def ensure_event_access(self, user: User, event_id: int) -> Event:
        event = await self.get_event(event_id)
        if event is None:
            raise ValueError("Event not found")
        if await self.can_manage_event(user, event_id):
            return event
        raise PermissionError("Access denied for this event")

    async def update_event(self, user: User, event_id: int, **changes) -> Event:
        event = await self.ensure_event_access(user, event_id)
        for field, value in changes.items():
            if hasattr(event, field):
                setattr(event, field, value)
        await self.db.commit()
        await self.db.refresh(event)
        return event

    async def delete_event(self, user: User, event_id: int) -> None:
        event = await self.ensure_event_access(user, event_id)
        await self.db.delete(event)
        await self.db.commit()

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
        starts_to = starts_to or add_three_months(now)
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

    async def get_frontend_events(
        self,
        city: str | None = None,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
        limit: int | None = None,
        offset: int = 0,
    ):
        logger.debug("Listing frontend events: limit=%s offset=%s", limit, offset)
        query = (
            select(Event)
            .where(*self._frontend_conditions(city, starts_from, starts_to))
            .order_by(Event.starts_at, Event.id)
            .offset(offset)
        )
        if limit is not None:
            query = query.limit(limit)
        result = await self.db.execute(query)
        return result.scalars().unique().all()

    async def count_frontend_events(
        self,
        city: str | None = None,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
    ) -> int:
        logger.debug("Counting frontend events")
        query = select(func.count(Event.id)).where(
            *self._frontend_conditions(city, starts_from, starts_to)
        )
        return await self.db.scalar(query) or 0

    async def get_cities(self):
        logger.debug("Listing event cities")
        query = (
            select(Event.city, func.count(Event.id).label("count"))
            .where(Event.city.is_not(None), func.trim(Event.city) != "")
            .group_by(Event.city)
            .order_by(Event.city)
        )
        result = await self.db.execute(query)
        return [{"city": city, "count": count} for city, count in result.all()]

    @staticmethod
    def _frontend_conditions(
        city: str | None,
        starts_from: datetime | None,
        starts_to: datetime | None,
    ):
        conditions = [Event.starts_at.is_not(None), func.trim(Event.title) != ""]
        if city:
            conditions.append(func.lower(Event.city) == city.lower())
        if starts_from is not None:
            conditions.append(Event.starts_at >= starts_from)
        if starts_to is not None:
            conditions.append(Event.starts_at <= starts_to)
        return conditions

    async def get_event(
        self,
        event_id: int,
    ):
        """Возвращает событие по внутреннему идентификатору."""
        logger.debug("Loading event %s", event_id)
        query = select(Event).where(Event.id == event_id)
        result = await self.db.execute(query)

        event = result.scalar_one_or_none()
        if event is None:
            logger.warning("Event %s not found", event_id)
        return event

    async def get_event_posts(
        self,
        event_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, object]]:
        query = text(
            """
            SELECT p.id, s.platform, p.title, p.url,
                COALESCE(p.published_at, p.posted_at) AS published_at
            FROM social_posts p
            JOIN artist_social_sources s ON s.id = p.source_id
            WHERE s.event_id = :event_id
            ORDER BY COALESCE(p.published_at, p.posted_at) DESC, p.id DESC
            LIMIT :limit OFFSET :offset
            """
        )
        result = await self.db.execute(
            query,
            {"event_id": event_id, "limit": limit, "offset": offset},
        )
        return [dict(row) for row in result.mappings().all()]

    async def get_event_news(self, event_id: int) -> list[News] | None:
        """Возвращает новости события или None, если событие не существует."""
        logger.debug("Loading event news using event_id: %s", event_id)
        event = await self.db.get(Event, event_id)
        if event is None:
            logger.warning("Event %s not found while loading news", event_id)
            return None

        result = await self.db.scalars(
            select(News)
            .where(News.event_id == event_id)
            .order_by(News.id.desc())
        )
        return result.all()


def add_three_months(value: datetime) -> datetime:
    """Добавляет три календарных месяца без внешних зависимостей."""
    month = value.month + 3
    year = value.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)
