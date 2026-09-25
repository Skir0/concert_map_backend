import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import async_session
from app.models.sync_run import SyncRun
from app.services.sync_worker import run_kudago_sync


router = APIRouter(
    prefix="/api/sync",
    tags=["Sync"],
)


async def get_db():
    async with async_session() as session:
        yield session


@router.post("/kudago", status_code=status.HTTP_202_ACCEPTED)
async def sync_kudago(
    city: str = Query(default="msk", min_length=1, max_length=32),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    active_sync = await db.scalar(
        select(SyncRun.id).where(
            SyncRun.city == city,
            SyncRun.status.in_(("queued", "running")),
        )
    )
    if active_sync is not None:
        raise HTTPException(status_code=409, detail="Sync is already running")

    run = SyncRun(city=city, page_size=page_size, status="queued")
    db.add(run)
    await db.commit()
    await db.refresh(run)

    asyncio.create_task(run_kudago_sync(run.id, city, page_size))

    return {
        "status": "queued",
        "sync_id": run.id,
    }


@router.get("/kudago/{sync_id}")
async def get_sync_status(
    sync_id: int,
    db: AsyncSession = Depends(get_db),
):
    run = await db.get(SyncRun, sync_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Sync run not found")

    return {
        "id": run.id,
        "city": run.city,
        "status": run.status,
        "received": run.received,
        "synced": run.synced,
        "skipped": run.skipped,
        "error": run.error,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }
