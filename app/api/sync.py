import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import async_session
from app.models.sync_run import SyncRun
from app.services.sync_worker import run_kudago_sync


router = APIRouter(
    prefix="/api/sync",
    tags=["Sync"],
)
logger = logging.getLogger(__name__)


async def get_db():
    async with async_session() as session:
        yield session


@router.post("/kudago", status_code=status.HTTP_202_ACCEPTED)
async def sync_kudago(
    city: str | None = Query(default=None, min_length=1, max_length=32),
    db: AsyncSession = Depends(get_db),
):
    """Создаёт фоновый запуск полной или городской синхронизации."""
    page_size = 100
    sync_scope = city or "__all__"
    active_sync = await db.scalar(
        select(SyncRun.id).where(
            SyncRun.city == sync_scope,
            SyncRun.status.in_(("queued", "running")),
        )
    )
    if active_sync is not None:
        raise HTTPException(status_code=409, detail="Sync is already running")

    run = SyncRun(city=sync_scope, page_size=page_size, status="queued")
    db.add(run)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Sync is already running")
    await db.refresh(run)

    asyncio.create_task(run_kudago_sync(run.id, city, page_size))
    logger.info(
        "KudaGo sync %s queued: scope=%s page_size=%s",
        run.id,
        sync_scope,
        page_size,
    )

    return {
        "status": "queued",
        "sync_id": run.id,
    }


@router.get("/kudago/{sync_id}")
async def get_sync_status(
    sync_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Возвращает прогресс фоновой синхронизации."""
    run = await db.get(SyncRun, sync_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Sync run not found")

    return {
        "id": run.id,
        "city": None if run.city == "__all__" else run.city,
        "scope": "all" if run.city == "__all__" else "city",
        "status": run.status,
        "received": run.received,
        "synced": run.synced,
        "inserted": run.inserted,
        "updated": run.updated,
        "unchanged": run.unchanged,
        "skipped": run.skipped,
        "current_page": run.current_page,
        "error": run.error,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }
