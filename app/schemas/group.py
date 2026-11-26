from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


NonEmptyString = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
DatabaseId = Annotated[int, Field(gt=0, le=2147483647)]


class CreateGroupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: DatabaseId
    departure_city: NonEmptyString | None = None
    shared_accommodation: bool = False
    average_age: NonEmptyString | None = None
    max_people_count: DatabaseId | None = None


class GroupResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    departure_city: str | None
    shared_accommodation: bool
    average_age: str | None
    telegram_invite_url: str | None
    current_people_count: int
    max_people_count: int | None


class ApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    user_id: int
    group_id: int


class GroupMembershipResponse(BaseModel):
    group: GroupResponse
    application: ApplicationResponse


class TelegramGroupInfoResponse(BaseModel):
    group_id: int
    event_id: int
    title: str
    username: str | None
    invite_url: str | None
    member_count: int
