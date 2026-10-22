from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ConcertMap Backend"
    app_version: str = "1.0.0"

    database_url: str
    jwt_secret_key: SecretStr = Field(min_length=32)
    access_token_expire_minutes: int = Field(default=60, gt=0)
    auth_cookie_secure: bool = True
    admin_email: str | None = None
    telegram_group_service_url: str | None = None
    telegram_group_service_token: SecretStr | None = None

    kudago_proxy_url: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
