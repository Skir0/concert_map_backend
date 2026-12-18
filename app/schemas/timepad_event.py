"""Validate the public Timepad event representation before importing it."""
from datetime import datetime, timezone
from math import isfinite
from pydantic import BaseModel, Field, field_validator

from app.core.text import clean_text

CITY_NAMES = {"msk": "Москва", "spb": "Санкт-Петербург"}


def normalize_city(value: str | None) -> str | None:
    if not value or not value.strip():
        return None
    value = value.strip()
    return CITY_NAMES.get(value.lower(), value)


class TimepadLocation(BaseModel):
    city: str | None = None
    address: str | None = None
    coordinates: tuple[float, float] | None = None

    @field_validator("address")
    @classmethod
    def clean_address(cls, value):
        return clean_text(value) or None if value is not None else None

    @field_validator("coordinates", mode="before")
    @classmethod
    def valid_coordinates(cls, value):
        # Invalid optional coordinates must not discard a valid concert.
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            return None
        try:
            lat, lon = map(float, value)
        except (ValueError, TypeError):
            return None
        if not (isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        return lat, lon


class TimepadEventPayload(BaseModel):
    id: int = Field(gt=0)
    name: str = Field(min_length=1)
    starts_at: datetime
    url: str | None = None
    location: TimepadLocation | None = None

    @field_validator("name")
    @classmethod
    def valid_name(cls, value):
        value = clean_text(value)
        if not value:
            raise ValueError("Event name is empty")
        return value

    @field_validator("starts_at")
    @classmethod
    def aware_date(cls, value):
        if value.tzinfo is None:
            raise ValueError("Event date must include a timezone")
        return value.astimezone(timezone.utc)

    def get_start_datetime(self) -> datetime:
        return self.starts_at


def parse_timepad_event(data: dict) -> TimepadEventPayload:
    return TimepadEventPayload.model_validate(data)
