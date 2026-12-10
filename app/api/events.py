import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.dependencies import get_current_user
from app.models.event import Event
from app.models.event_subscription import EventSubscription
from app.models.user import User
from app.schemas.db_event import (
    CityCount,
    FrontendEventResponse,
    FrontendEventsResponse,
)
from app.schemas.news import NewsResponse
from app.services.events import EventService, add_three_months
from app.services.news import NewsService


router = APIRouter(
    prefix="/api/events",
    tags=["Frontend Events"],
)
logger = logging.getLogger(__name__)

DATETIME_INPUT_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%d",
    "%d.%m.%Y %H:%M:%S",
    "%d.%m.%Y %H:%M",
    "%d.%m.%Y",
)


def parse_filter_datetime(
    value: str,
    *,
    end_of_day: bool = False,
) -> datetime:
    """Парсит дату из запроса в понятных форматах.

    Поддерживает YYYY-MM-DD, ДД.ММ.ГГГГ и вариации с временем.
    Дата без времени дополняется началом дня, либо концом дня
    когда end_of_day=True.
    """
    raw = value.strip()
    for date_format in DATETIME_INPUT_FORMATS:
        try:
            parsed = datetime.strptime(raw, date_format)
        except ValueError:
            continue
        if "%H" not in date_format:
            if end_of_day:
                parsed = parsed.replace(
                    hour=23,
                    minute=59,
                    second=59,
                    microsecond=999999,
                )
            else:
                parsed = parsed.replace(hour=0, minute=0, second=0, microsecond=0)
        return parsed.replace(tzinfo=timezone.utc)

    raise HTTPException(
        status_code=422,
        detail=(
            f"Invalid datetime {value!r}; expected formats: "
            "YYYY-MM-DD, DD.MM.YYYY, with optional HH:MM"
        ),
    )


def _parse_filters(
    date_from: str | None,
    date_to: str | None,
) -> tuple[datetime | None, datetime | None]:
    """Парсит общие фильтры и отклоняет перевёрнутый диапазон дат."""
    starts_from = (
        parse_filter_datetime(date_from) if date_from else None
    )
    starts_to = (
        parse_filter_datetime(date_to, end_of_day=True)
        if date_to
        else None
    )

    if (
        starts_from is not None
        and starts_to is not None
        and starts_from > starts_to
    ):
        logger.warning(
            "GET /api/events rejected: date_from=%r is after date_to=%r",
            date_from,
            date_to,
        )
        raise HTTPException(
            status_code=422,
            detail="date_from must not be later than date_to",
        )

    return starts_from, starts_to


@router.get("/cities", response_model=list[CityCount])
async def get_cities(
    db: AsyncSession = Depends(get_db),
):
    """Отдаёт список городов со счётчиком событий (для фильтров карты)."""
    started = time.monotonic()
    result = await EventService(db).get_cities()
    logger.info(
        "GET /api/events/cities completed: count=%s duration=%.3fs",
        len(result),
        time.monotonic() - started,
    )
    return result


@router.get("/upcoming", response_model=FrontendEventsResponse)
async def get_upcoming_events(
    city: str | None = Query(
        default=None,
        min_length=1,
        max_length=64,
        description="Название города (регистронезависимое точное совпадение)",
    ),
    date_from: str | None = Query(
        default=None,
        description="Начало периода (по умолчанию — сейчас)",
    ),
    date_to: str | None = Query(
        default=None,
        description="Конец периода (по умолчанию — три месяца вперёд)",
    ),
    limit: int | None = Query(
        default=None,
        ge=1,
        le=1000,
        description="Максимум событий в ответе",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Сколько событий пропустить",
    ),
    db: AsyncSession = Depends(get_db),
):
    """Отдаёт ближайшие валидные события (от сейчас до трёх месяцев)."""
    started = time.monotonic()
    now = datetime.now(timezone.utc)

    starts_from, starts_to = _parse_filters(date_from, date_to)
    starts_from = starts_from or now
    starts_to = starts_to or add_three_months(now)

    events = await EventService(db).get_frontend_events(
        city=city,
        starts_from=starts_from,
        starts_to=starts_to,
        limit=limit,
        offset=offset,
    )

    total = len(events)
    if limit is not None:
        total = await EventService(db).count_frontend_events(
            city=city,
            starts_from=starts_from,
            starts_to=starts_to,
        )

    logger.info(
        "GET /api/events/upcoming completed: count=%s total=%s "
        "duration=%.3fs",
        len(events),
        total,
        time.monotonic() - started,
    )

    return {"count": total, "events": events}


@router.get("", response_model=FrontendEventsResponse)
async def get_all_events(
    city: str | None = Query(
        default=None,
        min_length=1,
        max_length=64,
        description="Название города (регистронезависимое точное совпадение)",
    ),
    date_from: str | None = Query(
        default=None,
        description="Начало периода проведения события, например 2026-10-01",
    ),
    date_to: str | None = Query(
        default=None,
        description="Конец периода проведения события, например 31.10.2026",
    ),
    limit: int | None = Query(
        default=None,
        ge=1,
        le=1000,
        description="Максимум событий в ответе (по умолчанию — все)",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Сколько событий пропустить",
    ),
    db: AsyncSession = Depends(get_db),
):
    """Отдаёт валидные события из БД.

    Дата проведения попадает в диапазон [date_from, date_to]
    включительно; даты в ответе имеют формат ДД.ММ.ГГГГ ЧЧ:ММ.
    Без limit/offset возвращает все подходящие события за один запрос.
    """
    started = time.monotonic()

    starts_from, starts_to = _parse_filters(date_from, date_to)

    logger.info(
        "GET /api/events request: city=%r date_from=%r date_to=%r "
        "limit=%s offset=%s parsed_from=%s parsed_to=%s",
        city,
        date_from,
        date_to,
        limit,
        offset,
        starts_from.isoformat() if starts_from else None,
        starts_to.isoformat() if starts_to else None,
    )

    service = EventService(db)
    events = await service.get_frontend_events(
        city=city,
        starts_from=starts_from,
        starts_to=starts_to,
        limit=limit,
        offset=offset,
    )

    total = len(events)
    if limit is not None:
        total = await service.count_frontend_events(
            city=city,
            starts_from=starts_from,
            starts_to=starts_to,
        )

    duration = time.monotonic() - started
    logger.info(
        "GET /api/events completed: count=%s total=%s duration=%.3fs",
        len(events),
        total,
        duration,
    )

    return {"count": total, "events": events}


@router.get("/{event_id}", response_model=FrontendEventResponse)
async def get_event(
    event_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Отдаёт одно валидное событие по внутреннему идентификатору."""
    event = await EventService(db).get_event(event_id)

    if event is None or not event.starts_at or not event.title.strip():
        raise HTTPException(status_code=404, detail="Event not found")

    return event


@router.get("/{event_id}/news", response_model=list[NewsResponse])
async def get_event_news(
    event_id: int,
    db: AsyncSession = Depends(get_db),
):
    event_news = await NewsService(db).list_for_event_public(event_id)

    if event_news is None:
        raise HTTPException(status_code=404, detail="Event not found")

    return event_news


@router.get("/{event_id}/subscription")
async def get_event_subscription_status(
    event_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    event = await db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    subscription = await db.scalar(
        select(EventSubscription).where(
            EventSubscription.event_id == event_id,
            EventSubscription.user_id == user.id,
        )
    )
    return {"subscribed": subscription is not None}


@router.post("/{event_id}/subscription", status_code=status.HTTP_201_CREATED)
async def subscribe_to_event(
    event_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    event = await db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    subscription = await db.scalar(
        select(EventSubscription).where(
            EventSubscription.event_id == event_id,
            EventSubscription.user_id == user.id,
        )
    )
    if subscription is None:
        db.add(EventSubscription(event_id=event_id, user_id=user.id))
        await db.commit()
    return {"subscribed": True}


@router.delete("/{event_id}/subscription", status_code=status.HTTP_204_NO_CONTENT)
async def unsubscribe_from_event(
    event_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    subscription = await db.scalar(
        select(EventSubscription).where(
            EventSubscription.event_id == event_id,
            EventSubscription.user_id == user.id,
        )
    )
    if subscription is not None:
        await db.delete(subscription)
        await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
