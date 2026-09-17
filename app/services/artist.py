from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.artist import Artist


class ArtistService:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_artist(
        self,
        artist_id: int,
    ):
        result = await self.session.execute(
            select(Artist).where(Artist.id == artist_id)
        )
        return result.scalar_one_or_none()

    async def get_artists(
        self,
        search: str | None = None,
        genre: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ):
        query = select(Artist)

        if search:
            query = query.where(Artist.name.ilike(f"%{search}%"))

        if genre:
            query = query.where(Artist.genre.ilike(genre))

        result = await self.session.execute(
            query.order_by(Artist.name).limit(limit).offset(offset)
        )
        return list(result.scalars().all())
