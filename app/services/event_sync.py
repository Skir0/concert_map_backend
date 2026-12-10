import logging
import re
from datetime import datetime
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import TRACE
from app.models.event import Event
from app.services.geocoding import GeocodingService, extract_street_address
from app.services.timepad import TimepadService
from app.schemas.timepad_event import (
    TimepadEventPayload,
    parse_timepad_event,
    normalize_city,
)

logger = logging.getLogger(__name__)


async def delete_expired_events(
    session: AsyncSession,
    now: datetime | None = None,
) -> int:
    """Delete events older than three calendar months and their dependants."""
    cutoff = TimepadService.retention_cutoff(now)
    result = await session.scalars(
        select(Event).where(Event.starts_at < cutoff)
    )
    expired_events = result.all()
    for event in expired_events:
        await session.delete(event)
    if expired_events:
        await session.commit()
    logger.info(
        "Expired events removed: count=%s cutoff=%s",
        len(expired_events),
        cutoff.isoformat(),
    )
    return len(expired_events)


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
        geocoding_service: GeocodingService | None = None,
    ):
        self.session = session
        self.geocoding_service = geocoding_service or GeocodingService()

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
        await self._geocode_missing_coordinates(parsed_events, city)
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

    async def _geocode_missing_coordinates(
        self,
        events: list[TimepadEventPayload],
        city: str | None,
    ) -> None:
        """Заполняет координаты и сохраняет нормализованный адрес при успехе."""
        coordinates_by_query: dict[str, tuple[float, float] | None] = {}
        for event in events:
            location = event.location
            if location is None or location.coordinates is not None:
                continue

            address = (location.address or "").strip()
            if not address:
                continue

            street_address = extract_street_address(address)
            query = self._geocoding_query(location.city, street_address, city)
            if query is None:
                logger.info(
                    "Skipping geocoding for event %s: street and house "
                    "were not found in address %r",
                    event.id,
                    address,
                )
                continue
            if query not in coordinates_by_query:
                try:
                    results = await self.geocoding_service.search(query, limit=1)
                except httpx.HTTPStatusError as exc:
                    body = exc.response.text[:300].replace("\n", " ").strip()
                    logger.warning(
                        "Could not geocode Timepad event address %r: "
                        "provider=%s status=%s response=%r",
                        query,
                        getattr(self.geocoding_service, "provider_name", "unknown"),
                        exc.response.status_code,
                        body,
                    )
                    coordinates_by_query[query] = None
                except httpx.RequestError as exc:
                    logger.warning(
                        "Could not geocode Timepad event address %r: "
                        "provider=%s request_error=%s",
                        query,
                        getattr(self.geocoding_service, "provider_name", "unknown"),
                        type(exc).__name__,
                    )
                    coordinates_by_query[query] = None
                except ValueError as exc:
                    logger.warning(
                        "Could not geocode Timepad event address %r: %s",
                        query,
                        type(exc).__name__,
                    )
                    coordinates_by_query[query] = None
                else:
                    coordinates_by_query[query] = self._first_coordinates(results)

            coordinates = coordinates_by_query[query]
            if coordinates is not None:
                location.coordinates = coordinates
                # Persist the same minimized address that was used for geocoding.
                location.address = street_address

    @staticmethod
    def _geocoding_query(
        location_city: str | None,
        street_address: str | None,
        sync_city: str | None,
    ) -> str | None:
        if street_address is None:
            return None
        city = normalize_city(location_city) or normalize_city(sync_city)
        return f"{city}, {street_address}" if city else street_address

    @staticmethod
    def _first_coordinates(results: list[dict[str, Any]]) -> tuple[float, float] | None:
        if not results:
            return None
        try:
            latitude = float(results[0]["latitude"])
            longitude = float(results[0]["longitude"])
        except (KeyError, TypeError, ValueError):
            return None
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            return None
        return latitude, longitude

    @staticmethod
    def _parse_events(
        events: list[dict[str, Any]],
        starts_from: datetime,
        starts_to: datetime,
    ) -> tuple[list[TimepadEventPayload], int]:
        """Оставляет уникальные и подходящие по дате события."""
        parsed_by_id: dict[int, TimepadEventPayload] = {}
        skipped_count = 0
        for raw_event in events:
            try:
                event = parse_timepad_event(raw_event)
            except (ValidationError, ValueError):
                logger.warning("Skipping invalid Timepad event")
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
        events: list[TimepadEventPayload],
    ) -> dict[int, Event]:
        """Загружает существующие записи одним SQL-запросом."""
        if not events:
            return {}
        logger.debug("Loading %s existing event candidates", len(events))
        result = await self.session.execute(
            select(Event).where(
                Event.timepad_id.in_([event.id for event in events])
            )
        )
        return {
            event.timepad_id: event
            for event in result.scalars().all()
        }

    def _apply_events(
        self,
        events: list[TimepadEventPayload],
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
        event_data: TimepadEventPayload,
        city: str | None = None,
    ) -> Event:
        """Переносит нормализованные данные payload в ORM-модель."""
        if event is None:
            event = Event(timepad_id=event_data.id)
            self.session.add(event)
        event.title = event_data.name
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
            event_data.url
        )
        event.city = self._get_event_city(event_data) or normalize_city(city)

        return event

    def _has_changes(
        self,
        event: Event,
        event_data: TimepadEventPayload,
        city: str | None,
    ) -> bool:
        """Проверяет, отличается ли payload от записи в БД."""
        place_name, latitude, longitude = self._get_place_values(event_data)
        return any(
            (
                event.title != event_data.name,
                event.artist_name != self._get_artist_name(event_data),
                event.starts_at != event_data.get_start_datetime(),
                event.place_name != place_name,
                event.latitude != latitude,
                event.longitude != longitude,
                event.event_url != event_data.url,
                event.city != (self._get_event_city(event_data) or normalize_city(city)),
            )
        )

    @staticmethod
    def _get_place_values(
        event_data: TimepadEventPayload,
    ) -> tuple[str | None, float | None, float | None]:
        location = event_data.location
        if location is None:
            return None, None, None
        lat, lon = location.coordinates or (None, None)
        return (location.address or "").strip() or None, lat, lon

    @staticmethod
    def _get_artist_name(event_data: TimepadEventPayload) -> str | None:
        title = event_data.name.strip()
        match = _ARTIST_PREFIX.fullmatch(title) or _ARTIST_SUFFIX.fullmatch(title)
        if not match:
            return None
        artist_name = match.group(1).strip(" \t\r\n.,:;—–-«»\"'„”")
        return artist_name or None

    @staticmethod
    def _get_event_city(
        event_data: TimepadEventPayload,
    ) -> str | None:
        return normalize_city(event_data.location.city) if event_data.location else None
