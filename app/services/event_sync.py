from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.artist import Artist
from app.models.event import Event
from app.models.venue import Venue


class EventSyncService:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def sync_events(
        self,
        events: list[dict[str, Any]],
    ) -> int:
        synced_count = 0

        for event_data in events:
            try:
                await self._sync_event(event_data)
            except ValueError:
                continue

            synced_count += 1

        await self.session.commit()

        return synced_count

    async def _sync_event(
        self,
        event_data: dict[str, Any],
    ) -> Event:
        external_id = event_data.get("id")

        if external_id is None:
            raise ValueError(
                "KudaGo event does not contain id"
            )

        start_datetime = self._get_start_datetime(
            event_data
        )

        if start_datetime is None:
            raise ValueError(
                "KudaGo event does not contain start date"
            )

        event = await self._get_event_by_external_id(
            external_id
        )

        if event is None:
            event = Event(
                external_id=str(external_id),
                source="kudago",
            )

            self.session.add(event)

        event.title = event_data.get(
            "title",
            "Без названия",
        )

        event.description = event_data.get(
            "description"
        )

        event.event_url = event_data.get(
            "site_url"
        )

        event.image_url = self._get_image_url(
            event_data
        )

        event.price = self._get_price(
            event_data.get("price")
        )

        event.age_restriction = (
            event_data.get("age_restriction")
        )

        event.start_datetime = start_datetime
        event.end_datetime = self._get_end_datetime(
            event_data
        )

        venue_data = event_data.get("place")

        if not isinstance(venue_data, dict):
            venue_data = {}

        with self.session.no_autoflush:
            venue = await self._sync_venue(
                venue_data
            )

            event.venue = venue

            participants = event_data.get(
                "participants"
            )

            artist_data = self._get_artist(
                participants
            )

            if artist_data is None:
                artist_data = {}

            artist = await self._sync_artist(
                artist_data
            )

            event.artist = artist

        return event

    async def _get_event_by_external_id(
        self,
        external_id: int,
    ) -> Event | None:
        result = await self.session.execute(
            select(Event).where(
                Event.external_id == str(external_id)
            )
        )

        return result.scalar_one_or_none()

    async def _sync_venue(
        self,
        data: dict[str, Any],
    ) -> Venue:
        name = data.get("title") or "Unknown venue"

        latitude = None
        longitude = None

        coords = data.get("coords")

        if isinstance(coords, dict):
            latitude = coords.get("lat")
            longitude = coords.get("lon")

        result = await self.session.execute(
            select(Venue).where(
                Venue.name == name,
                Venue.latitude == latitude,
                Venue.longitude == longitude,
            )
        )

        venue = result.scalar_one_or_none()

        if venue is None:
            venue = Venue()

            self.session.add(venue)

        venue.name = name
        venue.address = data.get("address")
        venue.city = data.get("city") or data.get("location") or "Unknown city"
        venue.latitude = latitude
        venue.longitude = longitude

        return venue

    async def _sync_artist(
        self,
        data: dict[str, Any],
    ) -> Artist:
        name = data.get("name") or "Unknown artist"

        result = await self.session.execute(
            select(Artist).where(
                Artist.name == name
            )
        )

        artist = result.scalar_one_or_none()

        if artist is None:
            artist = Artist(
                name=name
            )

            self.session.add(artist)

        artist.name = name

        artist.description = data.get(
            "description"
        )

        artist.image_url = (
            data.get("image")
            or data.get("image_url")
        )

        artist.instagram_url = (
            data.get("instagram")
        )

        artist.telegram_url = (
            data.get("telegram")
        )

        artist.vk_url = (
            data.get("vk")
        )

        return artist

    @staticmethod
    def _get_artist(
        participants: Any,
    ) -> dict[str, Any] | None:
        if not isinstance(participants, list):
            return None

        for participant in participants:
            if not isinstance(
                participant,
                dict,
            ):
                continue

            return participant

        return None

    @staticmethod
    def _get_image_url(
        data: dict[str, Any],
    ) -> str | None:
        images = data.get("images")

        if isinstance(images, list) and images:
            first_image = images[0]

            if isinstance(first_image, dict):
                return (
                    first_image.get("image")
                    or first_image.get("source")
                )

        return data.get("image")

    @staticmethod
    def _get_price(
        price: Any,
    ) -> str | None:
        if price is None:
            return None

        if isinstance(price, str):
            return price

        if isinstance(price, dict):
            return price.get("name")

        return str(price)

    @staticmethod
    def _get_start_datetime(
        data: dict[str, Any],
    ) -> datetime | None:
        date = EventSyncService._get_first_date(data)

        if date is None:
            return None

        start = date.get("start")

        if not start:
            return None

        return datetime.fromtimestamp(
            start,
            tz=timezone.utc,
        )

    @staticmethod
    def _get_end_datetime(
        data: dict[str, Any],
    ) -> datetime | None:
        date = EventSyncService._get_first_date(data)

        if date is None:
            return None

        end = date.get("end")

        if not end:
            return None

        return datetime.fromtimestamp(
            end,
            tz=timezone.utc,
        )

    @staticmethod
    def _get_first_date(
        data: dict[str, Any],
    ) -> dict[str, Any] | None:
        dates = data.get("dates")

        if not isinstance(dates, list):
            return None

        if not dates:
            return None

        date = dates[0]

        if not isinstance(date, dict):
            return None

        return date
