from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event
from app.models.excluded_event import ExcludedTimepadEvent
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

    async def list_managed_events(self, user_id: int, created_by_current: bool = False) -> list[Event]:
        if await self._is_global_admin(user_id) and not created_by_current:
            return list((await self.db.scalars(
                select(Event).order_by(Event.starts_at, Event.id)
            )).all())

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

    async def create_event(self, user: User, **changes) -> Event:
        existing = await self.db.scalar(
            select(Event.id)
            .where(
                Event.title == changes["title"],
                Event.starts_at == changes["starts_at"],
            )
            .limit(1)
        )
        if existing is not None:
            raise ValueError("Такое событие уже существует в базе данных")

        minimum_timepad_id = await self.db.scalar(
            select(Event.timepad_id).order_by(Event.timepad_id.asc()).limit(1)
        )
        if minimum_timepad_id is not None and minimum_timepad_id < 0:
            timepad_id = minimum_timepad_id - 1
        else:
            timepad_id = -1

        event = Event(timepad_id=timepad_id, **changes)
        self.db.add(event)
        await self.db.flush()

        await self.db.execute(
            event_admin_events.insert().values(
                user_id=user.id,
                event_id=event.id,
            )
        )

        await self.db.commit()
        await self.db.refresh(event)
        return event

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
        # Положительные ID принадлежат Timepad; запись в той же транзакции,
        # чтобы синхронизация не вернула удалённое событие.
        if event.timepad_id > 0:
            await self.db.merge(ExcludedTimepadEvent(timepad_id=event.timepad_id))
        await self.db.delete(event)
        await self.db.commit()
