from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import async_session


async def get_db() -> AsyncIterator[AsyncSession]:
    """Общая зависимость FastAPI: одна сессия на запрос."""
    async with async_session() as session:
        yield session