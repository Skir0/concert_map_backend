import asyncio
from datetime import datetime, timezone
import calendar
import logging
from time import monotonic
from typing import Any

import httpx

from app.core.config import settings


BASE_URL = "https://kudago.com/public-api/v1.4"
TIMEOUT = httpx.Timeout(15, connect=5)
logger = logging.getLogger(__name__)

EVENT_FIELDS = "id,title,dates,place,site_url,participants,location"

ACCESS_DENIED_HINT = (
    "KudaGo вернул 403 Forbidden: доступ к API заблокирован на стороне "
    "сервиса (вероятно, по IP/региону). Укажите KUDAGO_PROXY_URL "
    "(например, российский прокси/VPN) в .env и повторите синхронизацию."
)


def _make_client() -> httpx.AsyncClient:
    """Создаёт клиент с учётом опционального прокси для KudaGo."""
    proxy = settings.kudago_proxy_url
    if proxy:
        logger.info("KudaGo client uses proxy from KUDAGO_PROXY_URL")
    return httpx.AsyncClient(timeout=TIMEOUT, proxy=proxy)


class KudaGoService:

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
        """Собирает единые параметры запроса к KudaGo."""
        params: dict[str, Any] = {
            "lang": "ru",
            "actual_since": start.isoformat(),
            "actual_until": end.isoformat(),
            "fields": EVENT_FIELDS,
            "expand": "place,dates,participants",
            "page": page,
            "page_size": page_size,
        }
        if city:
            params["location"] = city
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
    ) -> list[dict[str, Any]]:
        """Загружает все страницы и сразу пишет прогресс в лог."""
        events: list[dict[str, Any]] = []
        page = start_page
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
        """Запрашивает страницу и проверяет формат ответа KudaGo."""
        params = self._event_params(city, page, page_size, start, end)
        response = await self._get_with_retries(
            client, f"{BASE_URL}/events/", params
        )
        self._raise_for_access_denied(response)
        response.raise_for_status()
        data = response.json()
        results = data.get("results", [])
        if not isinstance(results, list):
            raise ValueError("KudaGo returned invalid results")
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
            "KudaGo events received: sync_id=%s scope=%s page=%s "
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
                "KudaGo event received: sync_id=%s scope=%s page=%s "
                "item=%s id=%s title=%r",
                sync_id,
                city or "all",
                page,
                index,
                event.get("id"),
                event.get("title"),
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
            "KudaGo events download completed: sync_id=%s scope=%s "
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
        params = {
            "lang": "ru",
            "fields": EVENT_FIELDS,
            "expand": "place,dates,participants",
        }

        async with _make_client() as client:
            response = await self._get_with_retries(
                client,
                f"{BASE_URL}/events/{event_id}/",
                params=params,
            )

            self._raise_for_access_denied(response)
            response.raise_for_status()

            return response.json()

    @staticmethod
    def _raise_for_access_denied(response: httpx.Response) -> None:
        """Преобразует блокировку API в понятную пользователю ошибку."""
        if response.status_code == 403:
            raise ValueError(ACCESS_DENIED_HINT)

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
                    "KudaGo request attempt %s/%s: %s",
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
                    "KudaGo request failed on attempt %s/%s: %s: %r",
                    attempt + 1,
                    attempts,
                    type(exc).__name__,
                    exc,
                )

            if attempt < attempts - 1:
                await asyncio.sleep(0.25 * (2**attempt))

        if last_error is None:
            if last_response is not None:
                return last_response
            raise RuntimeError("KudaGo request failed")

        raise last_error