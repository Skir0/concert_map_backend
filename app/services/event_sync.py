from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.artist import Artist
from app.models.event import Event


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

        starts_at = self._get_start_datetime(
            event_data
        )

        if starts_at is None:
            raise ValueError(
                "KudaGo event does not contain start date"
            )

        concert = await self._get_concert_by_kudago_id(
            external_id
        )

        if concert is None:
            concert = Event(kudago_id=int(external_id))
            self.session.add(concert)

        concert.title = event_data.get(
            "title",
            "Без названия",
        )
        concert.starts_at = starts_at
        concert.event_url = event_data.get("site_url") or ""

        with self.session.no_autoflush:
            place_data = event_data.get("place")
            if not isinstance(place_data, dict):
                place_data = {}
            concert.place_name = place_data.get("title") or "Не указано"
            concert.latitude, concert.longitude = self._get_coordinates(place_data)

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

            concert.artist = artist

        return concert

    async def _get_concert_by_kudago_id(
        self,
        external_id: int,
    ) -> Event | None:
        result = await self.session.execute(
            select(Event).where(
                Event.kudago_id == int(external_id)
            )
        )

        return result.scalar_one_or_none()

    @staticmethod
    def _get_coordinates(
        data: dict[str, Any],
    ) -> tuple[float, float]:
        coords = data.get("coords")
        if isinstance(coords, dict):
            try:
                return float(coords.get("lat", 0)), float(coords.get("lon", 0))
            except (TypeError, ValueError):
                pass
        return 0.0, 0.0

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

        artist.instagram_url = (
            data.get("instagram")
        )

        artist.telegram_url = (
            data.get("telegram")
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
