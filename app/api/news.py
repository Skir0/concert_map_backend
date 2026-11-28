from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.news import NewsResponse
from app.services.news import NewsService


router = APIRouter(prefix="/api/news", tags=["News"])


@router.get("/global", response_model=list[NewsResponse])
async def get_global_news(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await NewsService(db).list_global(limit=limit, offset=skip)

