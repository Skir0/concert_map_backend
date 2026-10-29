from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class PasswordCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=1024)


class EmailChangeRequest(PasswordCheck):
    new_email: EmailStr

    @field_validator("new_email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class ChangeConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=1, max_length=4096)


class PasswordChangeConfirmation(ChangeConfirmation):
    new_password: str = Field(min_length=1, max_length=1024)
