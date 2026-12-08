from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from typing_extensions import Self


NonEmptyString = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonEmptyString
    age: int | None = Field(default=None, strict=True, gt=0)
    city: NonEmptyString | None = None
    email: EmailStr | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.lower() if value else value


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonEmptyString | None = None
    age: int | None = Field(default=None, strict=True, gt=0)
    city: NonEmptyString | None = None
    email: EmailStr | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.lower() if value else value

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Name cannot be null")
        return self


class UserNameUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonEmptyString


class UserAgeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age: int = Field(strict=True, gt=0, le=2147483647)


class UserCityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: NonEmptyString


class UserEmailUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class RoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    age: int | None
    city: str | None
    email: str | None
    virify: bool
    avatar_url: str | None = None
    roles: list[RoleResponse] = Field(default_factory=list)
