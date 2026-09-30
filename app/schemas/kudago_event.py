from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class KudaGoCoords(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

    @field_validator("lat", "lon")
    @classmethod
    def finite(cls, value: float) -> float:
        if not isfinite(value):
            raise ValueError("coordinate must be finite")

        return value


class KudaGoPlace(BaseModel):
    id: int
    title: str
    address: str | None = None
    coords: KudaGoCoords | None = None


class KudaGoAgent(BaseModel):
    title: str


class KudaGoParticipant(BaseModel):
    agent: KudaGoAgent


class KudaGoDate(BaseModel):
    start: int | float | str

    @field_validator("start")
    @classmethod
    def valid_start(
        cls,
        value: int | float | str,
    ) -> int | float | str:

        if isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(
                    value.replace("Z", "+00:00")
                )
            except ValueError as exc:
                raise ValueError(
                    "invalid ISO 8601 start"
                ) from exc

            if parsed.tzinfo is None:
                parsed = parsed.replace(
                    tzinfo=timezone.utc
                )

            return value

        if not isfinite(float(value)) or float(value) <= 0:
            raise ValueError(
                "invalid UNIX start timestamp"
            )

        return value

    def to_datetime(self) -> datetime:
        if isinstance(self.start, str):
            value = datetime.fromisoformat(
                self.start.replace("Z", "+00:00")
            )

            return (
                value
                if value.tzinfo
                else value.replace(tzinfo=timezone.utc)
            )

        return datetime.fromtimestamp(
            float(self.start),
            tz=timezone.utc,
        )


class KudaGoEventPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int

    title: str = Field(
        min_length=1
    )

    dates: list[KudaGoDate] = Field(
        min_length=1
    )

    place: KudaGoPlace | None = None
    location: Any | None = None

    site_url: str | None = None
    participants: list[KudaGoParticipant] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def normalize_title(
        cls,
        value: str,
    ) -> str:

        value = value.strip()

        if not value:
            raise ValueError(
                "event title is empty"
            )

        return value

    def get_start_datetime(
        self,
        now: datetime | None = None,
    ) -> datetime:

        now = now or datetime.now(timezone.utc)

        candidates = []

        for event_date in self.dates:
            dt = event_date.to_datetime()

            if dt.tzinfo is None:
                dt = dt.replace(
                    tzinfo=timezone.utc
                )

            candidates.append(
                dt.astimezone(timezone.utc)
            )

        future = [
            dt
            for dt in candidates
            if dt >= now
        ]

        return min(
            future or candidates
        )


def parse_kudago_event(
    data: dict[str, Any],
) -> KudaGoEventPayload:

    return KudaGoEventPayload.model_validate(data)