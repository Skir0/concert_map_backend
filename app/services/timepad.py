import asyncio
from datetime import datetime, timezone
import calendar
import logging
from time import monotonic
from typing import Any

import httpx

from app.core.config import settings
from app.schemas.timepad_event import normalize_city


BASE_URL = "https://api.timepad.ru/v1"
TIMEOUT = httpx.Timeout(30, connect=15)
logger = logging.getLogger(__name__)

EVENT_FIELDS = "id,name,starts_at,url,location"

def _make_client() -> httpx.AsyncClient:
    headers = {"Accept": "application/json"}
    if settings.timepad_token:
        headers["Authorization"] = f"Bearer {settings.timepad_token.get_secret_value()}"
    return httpx.AsyncClient(timeout=TIMEOUT, headers=headers)



class TimepadService:

    @staticmethod
    def retention_cutoff(now: datetime | None = None) -> datetime:
        """Return the instant three calendar months before ``now``."""
        cutoff = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        month = cutoff.month - 3
        year = cutoff.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        day = min(cutoff.day, calendar.monthrange(year, month)[1])
        return cutoff.replace(year=year, month=month, day=day)

    @staticmethod
    def sync_window(now: datetime | None = None) -> tuple[datetime, datetime]:
        """Формирует окно синхронизации на текущий момент и три месяца вперёд."""
        start = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        month = start.month + 3
        year = start.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        day = min(start.day, calendar.monthrange(year, month)[1])
        end = start.replace(year=year, month=month, day=day)
        return start, end

    @staticmethod
    def _event_params(
        city: str | None,
        page: int,
        page_size: int,
        start: datetime,
        end: datetime,
    ) -> dict[str, Any]:
        """Собирает единые параметры запроса к Timepad."""
        if not 1 <= page_size <= 100 or page < 1:
            raise ValueError("Invalid Timepad pagination")
        params: dict[str, Any] = {
            "starts_at_min": start.isoformat(),
            "starts_at_max": end.isoformat(),
            "fields": EVENT_FIELDS,
            "limit": page_size,
            "skip": (page - 1) * page_size,
            "sort": "+id",
            "category_ids": "460",
        }
        if city:
            params["cities"] = normalize_city(city)
        return params

    async def get_events(
        self,
        city: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> list[dict[str, Any]]:
        """Возвращает одну страницу событий для публичного API."""
        start, end = self.sync_window()

        async with _make_client() as client:
            return await self._fetch_page(
                client,
                city,
                page,
                page_size,
                start,
                end,
            )

    async def get_all_events(
        self,
        city: str | None = None,
        page_size: int = 100,
        start_page: int = 1,
        max_pages: int | None = None,
        sync_id: int | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Загружает все страницы и сразу пишет прогресс в лог."""
        events: list[dict[str, Any]] = []
        page = start_page
        if start is None or end is None:
            start, end = self.sync_window()

        async with _make_client() as client:
            while max_pages is None or page < start_page + max_pages:
                page_started = monotonic()
                results = await self._fetch_page(
                    client,
                    city,
                    page,
                    page_size,
                    start,
                    end,
                )

                events.extend(results)
                self._log_page(
                    sync_id,
                    city,
                    page,
                    results,
                    len(events),
                    monotonic() - page_started,
                )
                if len(results) < page_size:
                    self._log_download_completed(
                        sync_id,
                        city,
                        page - start_page + 1,
                        len(events),
                    )
                    break
                page += 1
                await asyncio.sleep(settings.timepad_request_interval_seconds)

        return events

    async def _fetch_page(
        self,
        client: httpx.AsyncClient,
        city: str | None,
        page: int,
        page_size: int,
        start: datetime,
        end: datetime,
    ) -> list[dict[str, Any]]:
        """Запрашивает страницу и проверяет формат ответа Timepad."""
        params = self._event_params(city, page, page_size, start, end)
        response = await self._get_with_retries(
            client, f"{BASE_URL}/events", params
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Timepad returned invalid response")
        results = data.get("values")
        if not isinstance(results, list) or any(not isinstance(item, dict) for item in results):
            raise ValueError("Timepad returned invalid results")
        return results

    @staticmethod
    def _log_page(
        sync_id: int | None,
        city: str | None,
        page: int,
        events: list[dict[str, Any]],
        total: int,
        duration: float,
    ) -> None:
        """Логирует страницу и полученные события."""
        logger.info(
            "Timepad events received: sync_id=%s scope=%s page=%s "
            "count=%s total=%s duration=%.3fs",
            sync_id,
            city or "all",
            page,
            len(events),
            total,
            duration,
        )
        for index, event in enumerate(events, start=1):
            logger.debug(
                "Timepad event received: sync_id=%s scope=%s page=%s "
                "item=%s id=%s title=%r",
                sync_id,
                city or "all",
                page,
                index,
                event.get("id"),
                event.get("name"),
            )

    @staticmethod
    def _log_download_completed(
        sync_id: int | None,
        city: str | None,
        pages: int,
        total: int,
    ) -> None:
        """Логирует завершение загрузки всех страниц."""
        logger.info(
            "Timepad events download completed: sync_id=%s scope=%s "
            "pages=%s total=%s",
            sync_id,
            city or "all",
            pages,
            total,
        )

    async def get_event(
        self,
        event_id: int,
    ) -> dict[str, Any]:
        """Возвращает одно событие по внешнему идентификатору."""
        async with _make_client() as client:
            response = await self._get_with_retries(
                client, f"{BASE_URL}/events/{event_id}", {"fields": EVENT_FIELDS}
            )
            response.raise_for_status()
            return response.json()

    @staticmethod
    async def _get_with_retries(
        client: httpx.AsyncClient,
        url: str,
        params: dict[str, Any],
        attempts: int = 3,
    ) -> httpx.Response:
        """Повторяет временные сетевые ошибки с короткой задержкой."""
        last_response: httpx.Response | None = None
        last_error: httpx.RequestError | None = None

        for attempt in range(attempts):
            try:
                logger.info(
                    "Timepad request attempt %s/%s: %s",
                    attempt + 1,
                    attempts,
                    url,
                )
                response = await client.get(
                    url,
                    params=params,
                )
                last_response = response
                if response.status_code not in {429, 500, 502, 503, 504}:
                    return response
                if attempt == attempts - 1:
                    return response
            except httpx.RequestError as exc:
                last_error = exc
                logger.warning(
                    "Timepad request failed on attempt %s/%s: %s: %r",
                    attempt + 1,
                    attempts,
                    type(exc).__name__,
                    exc,
                )

            if attempt < attempts - 1:
                delay = 2 ** attempt
                if last_response is not None and last_response.status_code == 429:
                    delay = 60
                    retry_after = last_response.headers.get("Retry-After")
                    if retry_after:
                        try:
                            delay = max(0, float(retry_after))
                        except ValueError:
                            from email.utils import parsedate_to_datetime
                            try:
                                delay = max(0, (parsedate_to_datetime(retry_after) - datetime.now(timezone.utc)).total_seconds())
                            except (ValueError, TypeError, OverflowError):
                                pass
                await asyncio.sleep(delay)

        if last_error is None:
            if last_response is not None:
                return last_response
            raise RuntimeError("Timepad request failed")

        raise last_error
