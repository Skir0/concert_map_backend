import logging

import httpx
from pydantic import AnyHttpUrl, BaseModel, SecretStr, ValidationError

from app.core.config import settings
from app.models.event import Event


logger = logging.getLogger(__name__)


class TelegramGroupServiceNotConfigured(Exception):
    pass


class TelegramGroupServiceError(Exception):
    pass


class TelegramGroupResult(BaseModel):
    telegram_chat_id: int
    invite_url: AnyHttpUrl


class TelegramGroupService:
    def __init__(
        self,
        service_url: str | None = None,
        service_token: SecretStr | None = None,
    ):
        self.service_url = service_url or settings.telegram_group_service_url
        self.service_token = service_token or settings.telegram_group_service_token

    async def create_for_event(
        self, event: Event, group_id: int
    ) -> TelegramGroupResult:
        if (
            not self.service_url
            or not self.service_token
            or not self.service_token.get_secret_value()
        ):
            logger.warning("Telegram group creation is not configured")
            raise TelegramGroupServiceNotConfigured

        payload = {
            "group_id": group_id,
            "event_id": event.id,
            "title": event.title,
            "artist_name": event.artist_name,
            "starts_at": event.starts_at.isoformat() if event.starts_at else None,
            "place_name": event.place_name,
        }
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{self.service_url.rstrip('/')}/internal/groups",
                    json=payload,
                    headers={
                        "X-Internal-Token": self.service_token.get_secret_value(),
                    },
                )
                response.raise_for_status()
                group = TelegramGroupResult.model_validate(response.json())
                logger.info("Telegram group created for event %s", event.id)
                return group
        except (httpx.HTTPError, ValueError, ValidationError) as error:
            logger.error("Telegram group service request failed for event %s (%s)",
                         event.id, type(error).__name__)
            raise TelegramGroupServiceError(
                "Telegram group creation service failed"
            ) from error
