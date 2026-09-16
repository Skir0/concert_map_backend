from fastapi import APIRouter, Depends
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
    city: str = "msk",
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    kudago_service = KudaGoService()

    events = await kudago_service.get_events(
        city=city,
        page=page,
        page_size=page_size,
    )

    sync_service = EventSyncService(db)

    synced = await sync_service.sync_events(
        events
    )

    return {
        "status": "ok",
        "received": len(events),
        "synced": synced,
    }