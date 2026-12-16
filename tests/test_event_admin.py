from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.core.dependencies import user_can_manage_event
from app.models import Event, User
from app.models.rbac import Role, event_admin_events
from app.services.event_admin import EventAdminService
from app.services.events import EventService


@pytest.mark.asyncio
async def test_event_admin_manages_only_assigned_events(database_client):
    client, sessions = database_client

    async with sessions.begin() as session:
        user_role = await session.scalar(select(Role).where(Role.name == "user"))
        if user_role is None:
            user_role = Role(name="user")
            session.add(user_role)
            await session.flush()

        event_1 = Event(id=201, timepad_id=201, title="Alpha", starts_at=datetime(2026, 11, 10, tzinfo=timezone.utc))
        event_2 = Event(id=202, timepad_id=202, title="Beta", starts_at=datetime(2026, 11, 12, tzinfo=timezone.utc))
        session.add_all([event_1, event_2])
        await session.flush()

        manager = User(
            name="Event Manager",
            email="manager@example.com",
            virify=True,
            password_hash="hash",
            roles=[user_role],
        )
        outsider = User(
            name="Other User",
            email="outsider@example.com",
            virify=True,
            password_hash="hash",
            roles=[user_role],
        )
        session.add_all([manager, outsider])
        await session.flush()

        await session.execute(event_admin_events.insert().values(user_id=manager.id, event_id=event_1.id))

    async with sessions() as session:
        manager_db = await session.get(User, manager.id)
        outsider_db = await session.get(User, outsider.id)
        assert manager_db is not None
        assert outsider_db is not None

        service = EventAdminService(session)
        assert await user_can_manage_event(manager_db, event_1.id, session) is True
        assert await user_can_manage_event(manager_db, event_2.id, session) is False
        assert await user_can_manage_event(outsider_db, event_1.id, session) is False

        managed = await service.list_managed_events(manager_db.id)
        assert [event.id for event in managed] == [event_1.id]

        updated = await service.update_event(manager_db, event_1.id, title="Alpha Updated")
        assert updated.title == "Alpha Updated"

        with pytest.raises(PermissionError):
            await service.update_event(outsider_db, event_1.id, title="Denied")

        await service.delete_event(manager_db, event_1.id)
        assert await EventService(session).get_event(event_1.id) is None


@pytest.mark.asyncio
async def test_event_admin_is_not_global_admin(database_client):
    client, sessions = database_client

    async with sessions.begin() as session:
        user_role = await session.scalar(select(Role).where(Role.name == "user"))
        if user_role is None:
            user_role = Role(name="user")
            session.add(user_role)
            await session.flush()

        event = Event(id=203, timepad_id=203, title="Gamma", starts_at=datetime(2026, 11, 15, tzinfo=timezone.utc))
        user = User(
            name="Scoped Admin",
            email="scoped-admin@example.com",
            virify=True,
            password_hash="hash",
            roles=[user_role],
        )
        session.add_all([event, user])
        await session.flush()

        await session.execute(event_admin_events.insert().values(user_id=user.id, event_id=event.id))

    async with sessions.begin() as session:
        user_db = await session.get(User, user.id)
        assert user_db is not None
        assert await user_can_manage_event(user_db, event.id, session) is True
        assert await user_can_manage_event(user_db, 999999, session) is False

