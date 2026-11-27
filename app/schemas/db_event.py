from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, field_validator


DATETIME_DISPLAY_FORMAT = "%d.%m.%Y %H:%M"


def format_user_datetime(value: datetime) -> str:
    """Преобразует дату в формат, понятный пользователю: 08.10.2026 19:00."""
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc)
    return value.strftime(DATETIME_DISPLAY_FORMAT)


class EventResponse(BaseModel):
    id: int
    timepad_id: int
    artist_name: str | None
    title: str
    starts_at: datetime
    place_name: str | None
    city: str | None
    latitude: float | None
    longitude: float | None
    event_url: str | None

    model_config = ConfigDict(from_attributes=True)


EventListItem = EventResponse
EventMapItem = EventResponse


class FrontendEventResponse(BaseModel):
    """Событие для фронтенда: дата в формате ДД.ММ.ГГГГ ЧЧ:ММ."""

    id: int
    timepad_id: int
    title: str
    artist_name: str | None = None
    starts_at: str
    place_name: str | None = None
    city: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    event_url: str | None = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("starts_at", mode="before")
    @classmethod
    def _format_starts_at(cls, value: object) -> object:
        if isinstance(value, datetime):
            return format_user_datetime(value)
        return value


class FrontendEventsResponse(BaseModel):
    """Полный ответ фронтенду: все валидные события за один запрос."""

    count: int
    events: list[FrontendEventResponse]


class SocialPostResponse(BaseModel):
    id: int
    platform: str
    title: str
    url: str
    published_at: datetime | None


class CityCount(BaseModel):
    """Город и число событий в нём (для фильтров карты)."""

    city: str
    count: int
