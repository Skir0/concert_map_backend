import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock

import app.services.telegram_groups as telegram_groups
from app.models.event import Event
from app.schemas.group import CreateGroupRequest
from app.services.groups import GroupService
from app.services.telegram_groups import TelegramGroupResult, TelegramGroupService
from pydantic import SecretStr


def test_group_service_sends_event_and_artist_to_telegram_service(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "telegram_chat_id": -12345,
                "invite_url": "https://t.me/+invite-token",
            }

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            pass

        async def post(self, url, *, json, headers):
            captured.update(url=url, payload=json, headers=headers)
            return FakeResponse()

    monkeypatch.setattr(
        telegram_groups.httpx,
        "AsyncClient",
        lambda timeout: FakeClient(),
    )
    event = Event(
        id=7,
        title="Summer show",
        artist_name="The Artist",
        starts_at=datetime(2026, 10, 16, tzinfo=timezone.utc),
        place_name="Arena",
    )
    service = TelegramGroupService(
        service_url="http://telegram-bot:8100",
        service_token=SecretStr("shared-secret"),
    )

    group = asyncio.run(service.create_for_event(event, group_id=11))

    assert group.telegram_chat_id == -12345
    assert str(group.invite_url) == "https://t.me/+invite-token"
    assert captured == {
        "url": "http://telegram-bot:8100/internal/groups",
        "payload": {
            "group_id": 11,
            "event_id": 7,
            "title": "Summer show",
            "artist_name": "The Artist",
            "starts_at": "2026-10-16T00:00:00+00:00",
            "place_name": "Arena",
        },
        "headers": {"X-Internal-Token": "shared-secret"},
    }


def test_group_service_persists_telegram_id_and_invite_after_provisioning():
    event = Event(
        id=7,
        title="Summer show",
        artist_name="The Artist",
        starts_at=datetime(2026, 10, 16, tzinfo=timezone.utc),
        place_name="Arena",
    )
    application = Mock(id=1)
    db = AsyncMock()
    db.get.return_value = event
    db.scalar.return_value = application
    db.add = Mock(side_effect=lambda group: setattr(group, "id", 10))
    telegram_service = AsyncMock()
    telegram_service.create_for_event.return_value = TelegramGroupResult(
        telegram_chat_id=-12345,
        invite_url="https://t.me/+invite-token",
    )

    group, result_application = asyncio.run(
        GroupService(db, telegram_service).create_group(
            CreateGroupRequest(
                event_id=7,
                departure_city="Minsk",
                shared_accommodation=True,
            ),
            user_id=5,
        )
    )

    assert group.telegram_chat_id == -12345
    assert group.telegram_invite_url == "https://t.me/+invite-token"
    assert group.current_people_count == 1
    assert result_application is application
    telegram_service.create_for_event.assert_awaited_once_with(event, 10)
    db.commit.assert_awaited_once()
