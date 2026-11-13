import logging
import re
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event
from app.core.logging import TRACE
from app.schemas.kudago_event import (
    KudaGoEventPayload,
    parse_kudago_event,
)

logger = logging.getLogger(__name__)

_ARTIST_PREFIX = re.compile(
    r"^(?:концерт|выступление|шоу)\s+(?:группы|артиста|исполнителя)\s+"
    r"[«\"„]?(.+?)[»\"”]?(?:\s*[-—:]\s*.+)?$",
    re.IGNORECASE,
)
_ARTIST_SUFFIX = re.compile(
    r"^(.+?)\s*[-—:]\s*(?:концерт|выступление|шоу|live|тур|"
    r"концертная программа)\b.*$",
    re.IGNORECASE,
)


class EventSyncService:

    def __init__(
        self,
        session: AsyncSession,
    ):
        self.session = session

    async def sync_events(
        self,
        events: list[dict[str, Any]],
        starts_from: datetime,
        starts_to: datetime,
        city: str | None = None,
    ) -> dict[str, int]:
        """Валидирует batch, применяет изменения и фиксирует транзакцию."""
        parsed_events, skipped_count = self._parse_events(
            events,
            starts_from,
            starts_to,
        )
        existing_events = await self._load_existing(parsed_events)
        counters = self._apply_events(parsed_events, existing_events, city)

        await self.session.commit()

        logger.info(
            "Event sync saved to database: synced=%s, skipped=%s",
            len(parsed_events),
            skipped_count,
        )

        return {
            "synced": len(parsed_events),
            "skipped": skipped_count,
            **counters,
        }

    @staticmethod
    def _parse_events(
        events: list[dict[str, Any]],
        starts_from: datetime,
        starts_to: datetime,
    ) -> tuple[list[KudaGoEventPayload], int]:
        """Оставляет уникальные и подходящие по дате события."""
        parsed_by_id: dict[int, KudaGoEventPayload] = {}
        skipped_count = 0
        for raw_event in events:
            try:
                event = parse_kudago_event(raw_event)
            except (ValidationError, ValueError):
                logger.warning("Skipping invalid KudaGo event")
                skipped_count += 1
                continue
            if starts_from <= event.get_start_datetime() <= starts_to:
                parsed_by_id[event.id] = event
            else:
                logger.log(TRACE, "Skipping event %s outside sync window", event.id)
                skipped_count += 1
        return list(parsed_by_id.values()), skipped_count

    async def _load_existing(
        self,
        events: list[KudaGoEventPayload],
    ) -> dict[int, Event]:
        """Загружает существующие записи одним SQL-запросом."""
        if not events:
            return {}
        logger.debug("Loading %s existing event candidates", len(events))
        result = await self.session.execute(
            select(Event).where(
                Event.kudago_id.in_([event.id for event in events])
            )
        )
        return {
            event.kudago_id: event
            for event in result.scalars().all()
        }

    def _apply_events(
        self,
        events: list[KudaGoEventPayload],
        existing_events: dict[int, Event],
        city: str | None,
    ) -> dict[str, int]:
        """Разделяет события на новые, изменённые и неизменённые."""
        counters = {"inserted": 0, "updated": 0, "unchanged": 0}
        for event_data in events:
            existing = existing_events.get(event_data.id)
            if existing is None:
                counters["inserted"] += 1
                self._apply_event(None, event_data, city)
            elif self._has_changes(existing, event_data, city):
                counters["updated"] += 1
                self._apply_event(existing, event_data, city)
            else:
                counters["unchanged"] += 1
        return counters

    def _apply_event(
        self,
        event: Event | None,
        event_data: KudaGoEventPayload,
        city: str | None = None,
    ) -> Event:
        """Переносит нормализованные данные payload в ORM-модель."""
        if event is None:
            event = Event(kudago_id=event_data.id)
            self.session.add(event)
        event.title = event_data.title
        event.artist_name = self._get_artist_name(event_data)

        event.starts_at = (
            event_data.get_start_datetime()
        )

        (
            event.place_name,
            event.latitude,
            event.longitude,
        ) = self._get_place_values(event_data)

        event.event_url = (
            event_data.site_url
        )
        event.city = city or self._get_event_city(event_data)

        return event

    def _has_changes(
        self,
        event: Event,
        event_data: KudaGoEventPayload,
        city: str | None,
    ) -> bool:
        """Проверяет, отличается ли payload от записи в БД."""
        place_name, latitude, longitude = self._get_place_values(event_data)
        return any(
            (
                event.title != event_data.title,
                event.artist_name != self._get_artist_name(event_data),
                event.starts_at != event_data.get_start_datetime(),
                event.place_name != place_name,
                event.latitude != latitude,
                event.longitude != longitude,
                event.event_url != event_data.site_url,
                event.city != city and city is not None,
                city is None
                and event.city != self._get_event_city(event_data),
            )
        )

    @staticmethod
    def _get_place_values(
        event_data: KudaGoEventPayload,
    ) -> tuple[str | None, float | None, float | None]:
        if event_data.place is None:
            return None, None, None
        return (
            event_data.place.title.strip() or None,
            event_data.place.coords.lat if event_data.place.coords else None,
            event_data.place.coords.lon if event_data.place.coords else None,
        )

    @staticmethod
    def _get_artist_name(
        event_data: KudaGoEventPayload,
    ) -> str | None:
        for participant in event_data.participants:
            artist_name = participant.agent.title.strip()
            if artist_name:
                return artist_name

        title = event_data.title.strip()
        match = _ARTIST_PREFIX.fullmatch(title) or _ARTIST_SUFFIX.fullmatch(title)
        if not match:
            return None
        artist_name = match.group(1).strip(" \t\r\n.,:;—–-«»\"'„”")
        return artist_name or None

    @staticmethod
    def _get_event_city(
        event_data: KudaGoEventPayload,
    ) -> str | None:
        """Извлекает город из payload или из URL события."""
        location = getattr(event_data, "location", None)
        if isinstance(location, str):
            stripped = location.strip()
            if stripped:
                return stripped
        if isinstance(location, dict):
            for key in ("name", "slug", "title"):
                value = location.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        return EventSyncService._get_city_from_event_url(
            event_data.site_url,
        )

    @staticmethod
    def _get_city_from_event_url(
        url: str | None,
    ) -> str | None:
        """Извлекает slug города из URL вида kudago.com/<city>/event/..."""
        if not url:
            return None
        normalized = url if "://" in url else f"//{url}"
        segments = [
            segment
            for segment in urlparse(normalized).path.split("/")
            if segment
        ]
        if len(segments) >= 2 and segments[1] == "event":
            return segments[0]
        return None
