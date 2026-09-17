from fastapi import APIRouter, Depends, HTTPException, Query
import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import async_session
from app.services.event_sync import EventSyncService
from app.services.kudago import KudaGoService


router = APIRouter(
    prefix="/api/sync",
    tags=["Sync"],
)


async def get_db():
    async with async_session() as session:
        yield session


@router.post("/kudago")
async def sync_kudago(
    city: str = Query(default="msk"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    kudago_service = KudaGoService()

    try:
        events = await kudago_service.get_events(
            city=city,
            page=page,
            page_size=page_size,
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail="KudaGo API returned an error",
        ) from exc
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="KudaGo API is unavailable",
        ) from exc

    sync_service = EventSyncService(db)

    synced = await sync_service.sync_events(
        events
    )

    return {
        "status": "ok",
        "received": len(events),
        "synced": synced,
    }
