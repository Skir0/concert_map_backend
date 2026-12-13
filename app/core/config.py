import json
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ConcertMap Backend"
    app_version: str = "1.0.0"

    database_url: str
    jwt_secret_key: SecretStr = Field(min_length=32)
    # URL-safe base64 of a 32-byte key. A derived JWT-based fallback exists only
    # for backwards compatibility; production deployments should set this.
    support_message_encryption_key: SecretStr | None = None
    access_token_expire_minutes: int = Field(default=60, gt=0)
    auth_cookie_secure: bool = True
    # Swagger UI, ReDoc, /openapi.json and the /support-test page. Closed by
    # default (OWASP API9); enable only for local development.
    enable_api_docs: bool = False
    # Test environments only: scripts/seed_test_users.py creates test users, and
    # the demo accounts (DEMO_ACCOUNT_EMAILS) may sign in (OWASP A07, SEC-01).
    seed_test_users: bool = False
    base_url: str = "http://localhost:8000"
    avatar_storage_dir: str = "data/avatars"
    avatar_base_url: str | None = None
    mail_username: str = ""
    mail_password: SecretStr = SecretStr("")
    admin_email: str | None = None
    telegram_group_service_url: str | None = None
    telegram_group_service_token: SecretStr | None = None
    telegram_moderation_token: SecretStr | None = None
    telegram_admin_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    geocoding_url: str = (
        "https://geocode.arcgis.com/arcgis/rest/services/World/"
        "GeocodeServer/findAddressCandidates"
    )
    geocoding_timeout_seconds: float = Field(default=8, gt=0)

    timepad_token: SecretStr | None = None
    timepad_request_interval_seconds: float = Field(default=1.1, ge=0)
    timepad_sync_interval_seconds: int = Field(default=8 * 60 * 60, ge=60)
    cors_allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def parse_cors_allowed_origins(cls, value):
        if value is None or value == "":
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return []
            if text.startswith("["):
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except json.JSONDecodeError:
                    pass
            return [item.strip() for item in text.split(",") if item.strip()]
        return [str(value).strip()]

    @field_validator("telegram_admin_ids", mode="before")
    @classmethod
    def parse_telegram_admin_ids(cls, value):
        if value is None or value == "":
            return []
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                try:
                    value = json.loads(text)
                except json.JSONDecodeError as error:
                    raise ValueError("TELEGRAM_ADMIN_IDS must be comma-separated IDs or a JSON array") from error
            else:
                value = text.split(",")
        if isinstance(value, (list, tuple, set)):
            try:
                ids = [int(item) for item in value]
            except (TypeError, ValueError) as error:
                raise ValueError("TELEGRAM_ADMIN_IDS must contain integer IDs") from error
            if any(user_id <= 0 for user_id in ids):
                raise ValueError("TELEGRAM_ADMIN_IDS must contain positive IDs")
            return sorted(set(ids))
        raise ValueError("TELEGRAM_ADMIN_IDS must be a list of IDs")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
