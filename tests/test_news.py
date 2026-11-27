from datetime import datetime, timezone

import pytest
from sqlalchemy import delete, select

from app.models import Event, News, User


@pytest.mark.asyncio
async def test_news_supports_optional_author_and_url(database_client):
    _, sessions = database_client

    async with sessions.begin() as session:
        event = Event(
            id=901,
            timepad_id=1901,
            title="News Event",
            starts_at=datetime(2027, 1, 1, tzinfo=timezone.utc),
        )
        author = User(name="News Author", email="news-author@example.com")
        session.add_all([event, author])
        await session.flush()

        with_author = News(
            title="News with URL",
            event_id=event.id,
            event_admin_id=author.id,
            url="https://example.com/news/1",
        )
        without_author = News(title="News without optional fields", event=event)
        session.add_all([with_author, without_author])
        await session.flush()

        assert with_author.event is event
        assert with_author.event_admin is author
        assert without_author.event_admin is None
        assert without_author.url is None


@pytest.mark.asyncio
async def test_news_is_deleted_with_event_and_author_is_set_null(database_client):
    _, sessions = database_client

    async with sessions.begin() as session:
        event = Event(
            id=902,
            timepad_id=1902,
            title="Cascade Event",
            starts_at=datetime(2027, 1, 2, tzinfo=timezone.utc),
        )
        author = User(name="Removable Author", email="removable-author@example.com")
        session.add_all([event, author])
        await session.flush()
        retained = News(title="Retained News", event=event, event_admin=author)
        deleted = News(title="Deleted News", event_id=event.id)
        session.add_all([retained, deleted])
        await session.flush()
        retained_id = retained.id
        deleted_id = deleted.id
        event_id = event.id
        author_id = author.id

    async with sessions.begin() as session:
        await session.execute(delete(User).where(User.id == author_id))
        updated = await session.scalar(select(News).where(News.id == retained_id))
        assert updated is not None
        assert updated.event_admin_id is None

        await session.execute(delete(Event).where(Event.id == event_id))
        assert await session.scalar(select(News).where(News.id == retained_id)) is None
        assert await session.scalar(select(News).where(News.id == deleted_id)) is None
