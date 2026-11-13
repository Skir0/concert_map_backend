from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event
from app.models.news import News
from app.models.rbac import Role, event_admin_events, user_roles
from app.models.user import User


class EventAdminService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _is_global_admin(self, user_id: int) -> bool:
        role_id = await self.db.scalar(
            select(Role.id)
            .join(user_roles, user_roles.c.role_id == Role.id)
            .where(user_roles.c.user_id == user_id, Role.name == "admin")
            .limit(1)
        )
        return role_id is not None

    async def list_managed_events(self, user_id: int) -> list[Event]:
        if await self._is_global_admin(user_id):
            return list((await self.db.scalars(select(Event).order_by(Event.starts_at, Event.id))).all())

        result = await self.db.scalars(
            select(Event)
            .join(event_admin_events, event_admin_events.c.event_id == Event.id)
            .where(event_admin_events.c.user_id == user_id)
            .order_by(Event.starts_at, Event.id)
        )
        return [event for event in result.all()]

    async def can_manage_event(self, user: User, event_id: int) -> bool:
        if await self._is_global_admin(user.id):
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
        event = await self.db.get(Event, event_id)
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

    async def create_news(
        self,
        user: User,
        event_id: int,
        *,
        title: str,
        url: str | None,
    ) -> News:
        await self.ensure_event_access(user, event_id)
        news = News(
            title=title,
            event_id=event_id,
            event_admin_id=user.id,
            url=url,
        )
        self.db.add(news)
        await self.db.commit()
        await self.db.refresh(news)
        return news

    async def update_news(
        self,
        user: User,
        event_id: int,
        news_id: int,
        **changes,
    ) -> News:
        await self.ensure_event_access(user, event_id)
        news = await self.db.scalar(
            select(News).where(News.id == news_id, News.event_id == event_id)
        )
        if news is None:
            raise LookupError("News not found")
        for field, value in changes.items():
            setattr(news, field, value)
        await self.db.commit()
        await self.db.refresh(news)
        return news

    async def delete_news(self, user: User, event_id: int, news_id: int) -> None:
        await self.ensure_event_access(user, event_id)
        news = await self.db.scalar(
            select(News).where(News.id == news_id, News.event_id == event_id)
        )
        if news is None:
            raise LookupError("News not found")
        await self.db.delete(news)
        await self.db.commit()
