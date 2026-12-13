from typing import Annotated

from app.schemas.user import UserResponse as _UserResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator


NonEmptyString = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class RegisterRequest(LoginRequest):
    name: NonEmptyString
    age: int = Field(strict=True, gt=0, le=2147483647)
    city: NonEmptyString


# The profile returned by auth endpoints is the same contract as in /api/users.
UserResponse = _UserResponse
