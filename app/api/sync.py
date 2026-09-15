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
    page_size: int = 100,
    db: AsyncSession = Depends(get_db),
):
    kudago = KudaGoService()

    data = await kudago.get_events(
        city=city,
        page=1,
        page_size=page_size,
    )

    events = data.get("results", [])

    sync_service = EventSyncService(db)

    count = await sync_service.sync_events(
        events
    )

    return {
        "status": "ok",
        "city": city,
        "synced": count,
    }