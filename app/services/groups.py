import logging

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Application, Event, Group
from app.schemas.group import CreateGroupRequest

logger = logging.getLogger(__name__)


class EventNotFound(Exception):
    pass


class GroupNotFound(Exception):
    pass


class MembershipConflict(Exception):
    pass


class GroupService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_group(
        self, data: CreateGroupRequest, user_id: int,
    ) -> tuple[Group, Application]:
        # Authentication already starts a transaction on this request's session.
        # Commit only on success; get_db closes and rolls back failed requests.
        if await self.db.get(Event, data.event_id) is None:
            raise EventNotFound

        group = Group(**data.model_dump(), current_people_count=0)
        self.db.add(group)
        await self.db.flush()
        application = await self._add_member(group, user_id)
        await self.db.commit()

        logger.info("Created group %s for event %s", group.id, group.event_id)
        return group, application

    async def join_group(
        self, group_id: int, user_id: int,
    ) -> tuple[Group, Application]:
        # Serialize joins so concurrent requests cannot take the same last place.
        group = await self.db.scalar(
            select(Group).where(Group.id == group_id).with_for_update()
        )
        if group is None:
            raise GroupNotFound
        if (
            group.max_people_count is not None
            and group.current_people_count >= group.max_people_count
        ):
            raise MembershipConflict("Group is full")

        application = await self._add_member(group, user_id)
        await self.db.commit()

        logger.info("Created application %s for group %s", application.id, group.id)
        return group, application

    async def _add_member(self, group: Group, user_id: int) -> Application:
        application = await self.db.scalar(
            insert(Application)
            .values(event_id=group.event_id, group_id=group.id, user_id=user_id)
            .on_conflict_do_nothing(constraint="uq_applications_event_user")
            .returning(Application)
        )
        if application is None:
            raise MembershipConflict("User already has an application for this event")

        group.current_people_count += 1
        await self.db.flush()
        return application
