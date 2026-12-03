from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.search import SearchResponse
from app.services.search import SearchService

router = APIRouter(prefix="/api/search", tags=["Search"])


@router.get("", response_model=SearchResponse)
async def search(
    q: str | None = Query(None, min_length=1, max_length=500),
    type: Literal["event", "news"] | None = None,
    city: str | None = Query(None, min_length=1, max_length=64),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    artist: str | None = Query(None, min_length=1, max_length=200),
    place: str | None = Query(None, min_length=1, max_length=200),
    author_id: int | None = Query(None, gt=0),
    sort: Literal["relevance", "date", "title"] = "relevance",
    order: Literal["asc", "desc"] = "desc",
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Полнотекстовый поиск по событиям и новостям с фильтрами и сортировкой."""
    cleaned = {}
    for name, value in (("q", q), ("city", city), ("artist", artist), ("place", place)):
        cleaned[name] = value.strip() if value is not None else None
        if value is not None and not cleaned[name]:
            raise HTTPException(422, detail=f"{name} must not be blank")
    # Dates without an explicit timezone are interpreted as UTC.
    if date_from is not None and date_from.tzinfo is None:
        date_from = date_from.replace(tzinfo=timezone.utc)
    if date_to is not None and date_to.tzinfo is None:
        date_to = date_to.replace(tzinfo=timezone.utc)
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(422, detail="date_from must not be later than date_to")
    return await SearchService(db).search(
        **cleaned, type=type, date_from=date_from, date_to=date_to,
        author_id=author_id, sort=sort, order=order, limit=limit, offset=offset,
    )
