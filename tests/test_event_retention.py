from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event
from app.services.event_sync import delete_expired_events


pytestmark = pytest.mark.asyncio


async def test_delete_expired_events_deletes_via_orm_and_commits():
    now = datetime(2026, 5, 31, 12, 0, tzinfo=timezone.utc)
    expired_event = Event(
        id=1,
        timepad_id=101,
        title="Expired concert",
        starts_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    result = Mock()
    result.all.return_value = [expired_event]
    session = AsyncMock(spec=AsyncSession)
    session.scalars.return_value = result

    deleted_count = await delete_expired_events(session, now)

    assert deleted_count == 1
    session.delete.assert_awaited_once_with(expired_event)
    session.commit.assert_awaited_once()
    statement = session.scalars.await_args.args[0]
    assert statement.compile().params["starts_at_1"] == datetime(
        2026, 2, 28, 12, 0, tzinfo=timezone.utc
    )


async def test_delete_expired_events_does_not_commit_when_no_rows_expire():
    result = Mock()
    result.all.return_value = []
    session = AsyncMock(spec=AsyncSession)
    session.scalars.return_value = result

    assert await delete_expired_events(session) == 0

    session.delete.assert_not_awaited()
    session.commit.assert_not_awaited()
