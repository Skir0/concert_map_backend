from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import async_session
from app.models.artist import Artist
from app.schemas.artist import ArtistResponse
from app.schemas.db_event import EventListItem


router = APIRouter(
    prefix="/api/artists",
    tags=["Artists"],
)


async def get_db():
    async with async_session() as session:
        yield session


@router.get(
    "/",
    response_model=list[ArtistResponse],
)
async def get_artists(
    search: str | None = Query(
        default=None
    ),
    limit: int = Query(
        default=20,
        ge=1,
        le=100
    ),
    offset: int = Query(
        default=0,
        ge=0
    ),
    db: AsyncSession = Depends(get_db),
):
    query = select(Artist)

    if search:
        query = query.where(
            Artist.name.ilike(f"%{search}%")
        )

    query = (
        query
        .order_by(Artist.name)
        .limit(limit)
        .offset(offset)
    )

    result = await db.execute(query)

    return list(result.scalars().all())


@router.get(
    "/{artist_id}",
    response_model=ArtistResponse,
)
async def get_artist(
    artist_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Artist)
        .where(Artist.id == artist_id)
    )

    artist = result.scalar_one_or_none()

    if artist is None:
        raise HTTPException(
            status_code=404,
            detail="Artist not found",
        )

    return artist


@router.get(
    "/{artist_id}/events",
    response_model=list[EventListItem],
)
async def get_artist_events(
    artist_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Artist)
        .options(
            selectinload(Artist.events)
        )
        .where(Artist.id == artist_id)
    )

    artist = result.scalar_one_or_none()

    if artist is None:
        raise HTTPException(
            status_code=404,
            detail="Artist not found",
        )

    return artist.events