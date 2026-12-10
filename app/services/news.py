from __future__ import annotations

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import user_can_manage_event
from app.models.event import Event
from app.models.news import News
from app.models.user import User
from app.models.application import Application


class NewsService:
    """Complete CRUD and access rules for event and global news."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def _ensure_event_access(self, user: User, event_id: int) -> Event:
        event = await self.db.get(Event, event_id)
        if event is None:
            raise ValueError("Event not found")
        if not await user_can_manage_event(user, event_id, self.db):
            raise PermissionError("Access denied for this event")
        return event

    async def list_global(self, limit: int = 100, offset: int = 0) -> list[News]:
        result = await self.db.scalars(
            select(News).where(News.is_global.is_(True)).order_by(News.id.desc()).offset(offset).limit(limit)
        )
        return list(result.all())

    async def list_for_event(self, user: User, event_id: int) -> list[News]:
        await self._ensure_event_access(user, event_id)
        result = await self.db.scalars(
            select(News).where(News.event_id == event_id, News.is_global.is_(False)).order_by(News.id.desc())
        )
        return list(result.all())

    async def list_for_event_public(self, event_id: int) -> list[News] | None:
        if await self.db.get(Event, event_id) is None:
            return None
        result = await self.db.scalars(
            select(News)
            .where(News.event_id == event_id, News.is_global.is_(False))
            .order_by(News.id.desc())
        )
        return list(result.all())

    async def list_for_user(self, user_id: int, *, limit: int = 50, offset: int = 0) -> list[News]:
        result = await self.db.scalars(
            select(News)
            .join(Event, Event.id == News.event_id)
            .where(
                Event.applications.any(and_(
                    Application.user_id == user_id,
                    Application.group_id.is_(None),
                )),
                News.is_global.is_(False),
            )
            .order_by(Event.starts_at.desc(), Event.id.desc(), News.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.unique().all())

    async def list_all(
        self, *, limit: int = 100, offset: int = 0,
        is_global: bool | None = None, event_id: int | None = None,
    ) -> list[News]:
        query = select(News).order_by(News.id.desc()).offset(offset).limit(limit)
        if is_global is not None:
            query = query.where(News.is_global.is_(is_global))
        if event_id is not None:
            query = query.where(News.event_id == event_id)
        result = await self.db.scalars(query)
        return list(result.all())

    async def get_for_event(self, user: User, event_id: int, news_id: int) -> News:
        await self._ensure_event_access(user, event_id)
        news = await self.db.scalar(select(News).where(
            News.id == news_id, News.event_id == event_id, News.is_global.is_(False)
        ))
        if news is None:
            raise LookupError("News not found")
        return news

    async def get(self, news_id: int) -> News:
        news = await self.db.get(News, news_id)
        if news is None:
            raise LookupError("News not found")
        return news

    async def create_for_event(self, user: User, event_id: int, *, title: str, url: str | None) -> News:
        await self._ensure_event_access(user, event_id)
        return await self.create(
            user, title=title, url=url, event_id=event_id, is_global=False,
        )

    async def create(
        self, user: User, *, title: str, url: str | None,
        event_id: int | None, is_global: bool,
    ) -> News:
        self._validate_scope(event_id=event_id, is_global=is_global)
        if event_id is not None:
            await self._ensure_event_exists(event_id)
        news = News(
            title=title, event_id=event_id, is_global=is_global,
            event_admin_id=user.id, url=url,
        )
        return await self._save(news)

    async def update_for_event(self, user: User, event_id: int, news_id: int, **changes) -> News:
        news = await self.get_for_event(user, event_id, news_id)
        if changes.get("is_global") is True:
            raise ValueError("Global news must be managed through the admin API")
        changes.pop("is_global", None)
        self._apply_text_changes(news, changes)
        await self.db.commit()
        await self.db.refresh(news)
        return news

    async def update(self, news_id: int, **changes) -> News:
        news = await self.get(news_id)
        event_id = changes.pop("event_id", news.event_id)
        is_global = changes.pop("is_global", news.is_global)
        self._validate_scope(event_id=event_id, is_global=is_global)
        if event_id is not None:
            await self._ensure_event_exists(event_id)
        news.event_id = event_id
        news.is_global = is_global
        self._apply_text_changes(news, changes)
        await self.db.commit()
        await self.db.refresh(news)
        return news

    async def delete_for_event(self, user: User, event_id: int, news_id: int) -> None:
        news = await self.get_for_event(user, event_id, news_id)
        await self.db.delete(news)
        await self.db.commit()

    async def delete(self, news_id: int) -> None:
        news = await self.get(news_id)
        await self.db.delete(news)
        await self.db.commit()

    async def _ensure_event_exists(self, event_id: int) -> Event:
        event = await self.db.get(Event, event_id)
        if event is None:
            raise ValueError("Event not found")
        return event

    async def _save(self, news: News) -> News:
        self.db.add(news)
        await self.db.commit()
        await self.db.refresh(news)
        return news

    @staticmethod
    def _validate_scope(*, event_id: int | None, is_global: bool) -> None:
        if is_global and event_id is not None:
            raise ValueError("Global news cannot be attached to an event")
        if not is_global and event_id is None:
            raise ValueError("Event news requires event_id")

    @staticmethod
    def _apply_text_changes(news: News, changes: dict) -> None:
        for field in ("title", "url"):
            if field in changes:
                setattr(news, field, changes[field])
