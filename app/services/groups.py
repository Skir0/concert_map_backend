import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Application, Event, Group
from app.schemas.group import CreateGroupRequest
from app.services.telegram_groups import TelegramGroupService

logger = logging.getLogger(__name__)


class EventNotFound(Exception):
    pass


class GroupNotFound(Exception):
    pass


class MembershipConflict(Exception):
    pass


class GroupService:
    def __init__(
        self,
        db: AsyncSession,
        telegram_group_service: TelegramGroupService,
    ):
        self.db = db
        self.telegram_group_service = telegram_group_service

    async def create_group(
        self, data: CreateGroupRequest, user_id: int,
    ) -> tuple[Group, Application]:
        # Authentication already starts a transaction on this request's session.
        # Commit only on success; get_db closes and rolls back failed requests.
        event = await self.db.get(Event, data.event_id)
        if event is None:
            logger.warning("Cannot create group: event %s not found", data.event_id)
            raise EventNotFound

        group = Group(**data.model_dump(), current_people_count=0)
        self.db.add(group)
        await self.db.flush()
        application = await self._add_member(group, user_id)
        telegram_group = await self.telegram_group_service.create_for_event(
            event, group.id
        )
        group.telegram_chat_id = telegram_group.telegram_chat_id
        group.telegram_invite_url = str(telegram_group.invite_url)
        await self.db.commit()

        logger.info("Created group %s for event %s", group.id, group.event_id)
        return group, application

    async def list_groups(self, event_id: int) -> list[Group]:
        logger.debug("Listing groups for event %s", event_id)
        result = await self.db.scalars(
            select(Group)
            .where(
                Group.event_id == event_id,
                Group.telegram_invite_url.is_not(None),
            )
            .order_by(Group.id)
        )
        return list(result.all())

    async def join_group(
        self, group_id: int, user_id: int,
    ) -> tuple[Group, Application]:
        # Serialize joins so concurrent requests cannot take the same last place.
        group = await self.db.scalar(
            select(Group).where(Group.id == group_id).with_for_update()
        )
        if group is None:
            logger.warning("Cannot join group %s: not found", group_id)
            raise GroupNotFound
        if (
            group.max_people_count is not None
            and group.current_people_count >= group.max_people_count
        ):
            logger.warning("Cannot join group %s: capacity reached", group_id)
            raise MembershipConflict("Group is full")

        application = await self._add_member(group, user_id)
        await self.db.commit()

        logger.info("Created application %s for group %s", application.id, group.id)
        return group, application

    async def _add_member(self, group: Group, user_id: int) -> Application:
        existing = await self.db.scalar(
            select(Application).where(
                Application.event_id == group.event_id,
                Application.user_id == user_id,
            )
        )
        if existing is not None:
            if existing.group_id is not None:
                logger.warning("Duplicate membership: user=%s event=%s", user_id, group.event_id)
                raise MembershipConflict("User already has an application for this event")
            existing.group_id = group.id
            application = existing
        else:
            application = Application(
                event_id=group.event_id,
                group_id=group.id,
                user_id=user_id,
            )
            self.db.add(application)

        group.current_people_count += 1
        await self.db.flush()
        return application
