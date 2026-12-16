import html
import logging
import re
from datetime import datetime
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import TRACE
from app.models.event import Event
from app.models.excluded_event import ExcludedTimepadEvent
from app.services.geocoding import GeocodingService, parse_street_address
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
        """Добавляет новые события; существующие и удалённые не трогает.

        Timepad даёт только стартовые данные: дальше событием владеют
        администраторы. Событие без валидных координат не добавляется и
        будет проверено снова при следующем запуске.
        """
        parsed_events, skipped_count = self._parse_events(events, starts_from, starts_to)
        ids = [event.id for event in parsed_events]
        existing_ids = await self._load_ids(Event.timepad_id, ids)
        excluded_ids = await self._load_ids(ExcludedTimepadEvent.timepad_id, ids)
        # Не держим транзакцию открытой, пока отвечает геокодер.
        await self.session.commit()

        rows: list[dict[str, Any]] = []
        coordinates_by_query: dict[str, tuple[float, float] | None] = {}
        for event in parsed_events:
            if event.id in existing_ids:
                continue
            row = None
            if event.id not in excluded_ids:
                row = await self._build_row(event, city, coordinates_by_query)
            if row is None:
                skipped_count += 1
            else:
                rows.append(row)

        inserted = await self._insert_new(rows)
        await self.session.commit()

        # Конфликт при вставке значит, что событие уже появилось в БД.
        unchanged = len(existing_ids) + len(rows) - inserted
        logger.info(
            "Event sync saved to database: inserted=%s, unchanged=%s, skipped=%s",
            inserted, unchanged, skipped_count,
        )
        return {
            "synced": inserted + unchanged,
            "inserted": inserted,
            "updated": 0,
            "unchanged": unchanged,
            "skipped": skipped_count,
        }

    async def _load_ids(self, column, ids: list[int]) -> set[int]:
        if not ids:
            return set()
        return set((await self.session.scalars(select(column).where(column.in_(ids)))).all())

    async def _insert_new(self, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0
        statement = (
            insert(Event)
            .on_conflict_do_nothing(index_elements=[Event.timepad_id])
            .returning(Event.id)
        )
        return len((await self.session.scalars(statement, rows)).all())

    async def _build_row(
        self,
        event: TimepadEventPayload,
        sync_city: str | None,
        coordinates_by_query: dict[str, tuple[float, float] | None],
    ) -> dict[str, Any] | None:
        """Строка для вставки или None, если координаты получить не удалось."""
        location = event.location
        if location is None:
            return None
        address = (location.address or "").strip()
        street = parse_street_address(address) if address else None
        event_city = self._get_event_city(event) or normalize_city(sync_city)

        coordinates = location.coordinates
        # Без улицы и дома не геокодируем: по названию клуба легко получить чужую точку.
        if coordinates is None and street is not None:
            query = f"{event_city}, {street.query}" if event_city else street.query
            if query not in coordinates_by_query:
                coordinates_by_query[query] = await self._geocode(query)
            coordinates = coordinates_by_query[query]
        if coordinates is None:
            logger.info("Event %s not added: no valid coordinates", event.id)
            return None

        return {
            "timepad_id": event.id,
            "title": event.name,
            "artist_name": self._get_artist_name(event),
            "starts_at": event.get_start_datetime(),
            "place_name": street.display if street else self._clean_address(address),
            "source_address": address or None,
            "city": event_city,
            "latitude": coordinates[0],
            "longitude": coordinates[1],
            "event_url": event.url,
        }

    async def _geocode(self, query: str) -> tuple[float, float] | None:
        try:
            results = await self.geocoding_service.search(query, limit=1)
        except httpx.HTTPStatusError as exc:
            body = exc.response.text[:300].replace("\n", " ").strip()
            logger.warning(
                "Could not geocode Timepad event address %r: status=%s response=%r",
                query, exc.response.status_code, body,
            )
            return None
        except (httpx.RequestError, ValueError) as exc:
            logger.warning(
                "Could not geocode Timepad event address %r: %s",
                query, type(exc).__name__,
            )
            return None
        return self._first_coordinates(results)

    @staticmethod
    def _clean_address(address: str) -> str | None:
        """Адрес, который не удалось разобрать: без HTML и лишних пробелов."""
        text = re.sub(r"<[^>]*>", " ", html.unescape(address))
        return " ".join(text.split()) or None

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
