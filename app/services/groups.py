import logging

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Application, Event, Group, User
from app.schemas.group import CreateGroupRequest, UserInput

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
        self, data: CreateGroupRequest,
    ) -> tuple[Group, Application]:
        async with self.db.begin():
            if await self.db.get(Event, data.event_id) is None:
                raise EventNotFound

            group = Group(**data.model_dump(exclude={"user"}), current_people_count=0)
            self.db.add(group)
            await self.db.flush()
            application = await self._add_member(group, data.user)

        logger.info("Created group %s for event %s", group.id, group.event_id)
        return group, application

    async def join_group(
        self, group_id: int, user: UserInput,
    ) -> tuple[Group, Application]:
        async with self.db.begin():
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

            application = await self._add_member(group, user)

        logger.info("Created application %s for group %s", application.id, group.id)
        return group, application

    async def _add_member(self, group: Group, user: UserInput) -> Application:
        # Reuse existing profiles without overwriting them, including concurrent inserts.
        await self.db.execute(
            insert(User).values(**user.model_dump()).on_conflict_do_nothing(
                index_elements=[User.id],
            )
        )
        application = await self.db.scalar(
            insert(Application)
            .values(event_id=group.event_id, group_id=group.id, user_id=user.id)
            .on_conflict_do_nothing(constraint="uq_applications_event_user")
            .returning(Application)
        )
        if application is None:
            raise MembershipConflict("User already has an application for this event")

        group.current_people_count += 1
        await self.db.flush()
        return application
