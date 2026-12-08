from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from typing_extensions import Self
from datetime import datetime

from app.schemas.db_event import EventResponse
from app.schemas.group import GroupResponse
from app.schemas.user import UserResponse


NonEmptyString = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
PositiveInt = Annotated[int, Field(strict=True, gt=0, le=2147483647)]


class AdminUserDetail(BaseModel):
    user: UserResponse
    events: list[EventResponse]
    groups: list[GroupResponse]


class AdminUserRolesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: NonEmptyString


class AdminUserRolesResponse(BaseModel):
    user_id: int
    role: str


class AdminGroupDetail(BaseModel):
    group: GroupResponse
    members: list[UserResponse]


class AdminGroupUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    departure_city: NonEmptyString | None = None
    shared_accommodation: bool = False
    average_age: NonEmptyString | None = None
    max_people_count: PositiveInt | None = None

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class AdminApplicationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    group_id: PositiveInt | None


class EventAdminCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: NonEmptyString
    artist_name: str | None = None
    place_name: NonEmptyString
    city: str | None = None
    event_url: str | None = None
    starts_at: datetime
    latitude: float | None = None
    longitude: float | None = None


class EventAdminUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: NonEmptyString | None = None
    artist_name: str | None = None
    place_name: str | None = None
    city: str | None = None
    event_url: str | None = None
    starts_at: datetime | None = None
    latitude: float | None = None
    longitude: float | None = None

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self
