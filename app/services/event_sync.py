import logging
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event
from app.schemas.kudago_event import (
    KudaGoEventPayload,
    parse_kudago_event,
)

logger = logging.getLogger(__name__)


class EventSyncService:

    def __init__(
        self,
        session: AsyncSession,
    ):
        self.session = session

    async def sync_events(
        self,
        events: list[dict[str, Any]],
    ) -> dict[str, int]:

        parsed_events: list[KudaGoEventPayload] = []
        skipped_count = 0

        for raw_event in events:

            try:
                event = parse_kudago_event(
                    raw_event
                )

                parsed_events.append(event)

            except (
                ValidationError,
                ValueError,
            ):
                skipped_count += 1
                continue

        existing_events: dict[int, Event] = {}
        if parsed_events:
            result = await self.session.execute(
                select(Event).where(
                    Event.kudago_id.in_([event.id for event in parsed_events])
                )
            )
            existing_events = {
                event.kudago_id: event
                for event in result.scalars().all()
            }

        for event_data in parsed_events:
            self._apply_event(existing_events.get(event_data.id), event_data)

        await self.session.commit()

        logger.info(
            "Event sync saved to database: synced=%s, skipped=%s",
            len(parsed_events),
            skipped_count,
        )

        return {
            "synced": len(parsed_events),
            "skipped": skipped_count,
        }

    async def _sync_event(
            self,
            event_data: KudaGoEventPayload,
    ) -> Event:
        event = await self._get_event_by_kudago_id(event_data.id)
        return self._apply_event(event, event_data)

    def _apply_event(
        self,
        event: Event | None,
        event_data: KudaGoEventPayload,
    ) -> Event:
        if event is None:
            event = Event(kudago_id=event_data.id)
            self.session.add(event)
        event.title = event_data.title
        event.artist_name = self._get_artist_name(event_data)

        event.starts_at = (
            event_data.get_start_datetime()
        )

        if event_data.place is None:
            event.place_name = None
            event.latitude = None
            event.longitude = None
        else:
            event.place_name = event_data.place.title.strip() or None
            event.latitude = (
                event_data.place.coords.lat
                if event_data.place.coords
                else None
            )
            event.longitude = (
                event_data.place.coords.lon
                if event_data.place.coords
                else None
            )

        event.event_url = (
            event_data.site_url
        )

        return event

    async def _get_event_by_kudago_id(
        self,
        external_id: int,
    ) -> Event | None:

        result = await self.session.execute(
            select(Event).where(
                Event.kudago_id == external_id
            )
        )

        return result.scalar_one_or_none()

    @staticmethod
    def _get_artist_name(
        event_data: KudaGoEventPayload,
    ) -> str | None:
        for participant in event_data.participants:
            artist_name = participant.agent.title.strip()
            if artist_name:
                return artist_name
        return None
