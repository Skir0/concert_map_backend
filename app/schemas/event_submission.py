from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.text import clean_text


class EventSubmissionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    starts_at: datetime
    ends_at: datetime | None = None
    city: str | None = None
    venue_name: str = Field(..., min_length=1, max_length=255)
    venue_address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    website_url: str = Field(..., min_length=1, max_length=2048)
    image_url: str | None = None
    organizer_name: str | None = None
    artist_name: str | None = None
    source_type: Literal["site", "telegram", "manual", "api"] = "site"

    @field_validator("title", "venue_name", "city", "organizer_name", "artist_name", "description", "venue_address")
    @classmethod
    def strip_and_validate_strings(cls, value, info):
        if value is None:
            return value
        cleaned = clean_text(value, keep_newlines=info.field_name == "description")
        if not cleaned:
            return None
        return cleaned

    @field_validator("website_url", "image_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        cleaned = value.strip()
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("URL is invalid")
        return cleaned

    @field_validator("starts_at")
    @classmethod
    def validate_starts_at(cls, value: datetime) -> datetime:
        now = datetime.now(timezone.utc)
        if value.tzinfo is not None:
            value_utc = value.astimezone(timezone.utc)
        else:
            value_utc = value.replace(tzinfo=timezone.utc)
        if value_utc <= now:
            raise ValueError("Дата проведения должна быть в будущем")
        return value

    @model_validator(mode="after")
    def validate_ranges(self):
        if self.ends_at is not None and self.ends_at <= self.starts_at:
            raise ValueError("Дата окончания должна быть позже даты начала")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together")
        if self.latitude is not None and not -90 <= self.latitude <= 90:
            raise ValueError("Latitude must be between -90 and 90")
        if self.longitude is not None and not -180 <= self.longitude <= 180:
            raise ValueError("Longitude must be between -180 and 180")
        return self


class EventSubmissionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    description: str | None = None
    starts_at: datetime
    ends_at: datetime | None = None
    city: str | None = None
    venue_name: str
    venue_address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    website_url: str | None = None
    image_url: str | None = None
    organizer_name: str | None = None
    artist_name: str | None = None
    source_type: str
    status: str
    rejection_reason: str | None = None
    reviewed_by_admin_id: int | None = None
    reviewed_by_telegram_id: int | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class EventSubmissionCreateResponse(BaseModel):
    message: str
    submission: EventSubmissionRead


class EventSubmissionReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject"]
    rejection_reason: str | None = None

    @model_validator(mode="after")
    def validate_reason(self):
        if self.action == "reject" and not (self.rejection_reason and self.rejection_reason.strip()):
            raise ValueError("rejection_reason is required when rejecting")
        return self


class EventSubmissionAdminRead(EventSubmissionRead):
    user_email: str | None = None
    user_name: str | None = None


class UserExperienceLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    source_type: str
    source_id: int | None = None
    delta: int
    reason: str
    created_at: datetime


class UserExperienceRead(BaseModel):
    user_id: int
    experience_points: int
    logs: list[UserExperienceLogRead] = Field(default_factory=list)
