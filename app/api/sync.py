import logging
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.dependencies import require_admin
from app.models.sync_run import SyncRun
from app.services.sync_worker import run_timepad_sync
from app.schemas.timepad_event import normalize_city


router = APIRouter(
    prefix="/api/sync",
    tags=["Sync"],
    dependencies=[Depends(require_admin)],
)
logger = logging.getLogger(__name__)

PAGE_SIZE = 100
ALL_CITIES_SCOPE = "__all__"


@router.post("/timepad")
async def sync_timepad_all(
    db: AsyncSession = Depends(get_db),
):
    """Детерминированно синхронизирует все события из Timepad в БД.

    Запрос блокируется до полного завершения синхронизации
    и возвращает итоговый результат.
    """
    return await _run_sync(db, city=None)


@router.post("/timepad/{city}")
async def sync_timepad_city(
    city: str = Path(..., min_length=1, max_length=32),
    db: AsyncSession = Depends(get_db),
):
    """Детерминированно синхронизирует события одного города в БД.

    Запрос блокируется до полного завершения синхронизации
    и возвращает итоговый результат.
    """
    return await _run_sync(db, city=city)


async def _run_sync(
    db: AsyncSession,
    city: str | None,
) -> JSONResponse:
    """Создаёт запись запуска, выполняет синхронизацию и отдаёт итог."""
    city = normalize_city(city)
    scope = city or ALL_CITIES_SCOPE
    logger.info(
        "Sync request received: scope=%s city=%s page_size=%s",
        "all" if city is None else "city",
        city,
        PAGE_SIZE,
    )

    await _ensure_no_active_sync(db, scope)

    run = SyncRun(city=scope, page_size=PAGE_SIZE, status="queued")
    db.add(run)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        logger.warning(
            "Sync request rejected: concurrent sync already active "
            "scope=%s",
            scope,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Sync is already running",
        )
    await db.refresh(run)

    logger.info(
        "Sync run %s created: scope=%s status=queued",
        run.id,
        scope,
    )

    started = time.monotonic()
    await run_timepad_sync(run.id, city, PAGE_SIZE)
    duration = time.monotonic() - started

    await db.refresh(run)

    payload = _build_run_payload(run, duration)
    if run.status == "succeeded":
        logger.info(
            "Sync run %s finished: status=succeeded duration=%.3fs "
            "received=%s inserted=%s updated=%s unchanged=%s skipped=%s",
            run.id,
            duration,
            run.received,
            run.inserted,
            run.updated,
            run.unchanged,
            run.skipped,
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=payload)

    logger.error(
        "Sync run %s finished: status=failed duration=%.3fs error=%s",
        run.id,
        duration,
        run.error,
    )
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content=payload,
    )


async def _ensure_no_active_sync(
    db: AsyncSession,
    scope: str,
) -> None:
    """Отклоняет запрос, если синхронизация такого scope уже идёт."""
    active_sync = await db.scalar(
        select(SyncRun.id).where(
            or_(SyncRun.city == scope, SyncRun.city == ALL_CITIES_SCOPE, scope == ALL_CITIES_SCOPE),
            SyncRun.status.in_(("queued", "running")),
        )
    )
    if active_sync is not None:
        logger.warning(
            "Sync request rejected: sync run %s is already %s scope=%s",
            active_sync,
            "active",
            scope,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Sync is already running",
        )


def _build_run_payload(run: SyncRun, duration: float) -> dict[str, Any]:
    """Собирает детерминированный ответ по итогам запуска."""
    return jsonable_encoder(
        {
            "sync_id": run.id,
            "status": run.status,
            "scope": "all" if run.city == ALL_CITIES_SCOPE else "city",
            "city": None if run.city == ALL_CITIES_SCOPE else run.city,
            "received": run.received,
            "synced": run.synced,
            "inserted": run.inserted,
            "updated": run.updated,
            "unchanged": run.unchanged,
            "skipped": run.skipped,
            "error": run.error,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
            "duration_seconds": round(duration, 3),
        }
    )


@router.get("/timepad/{sync_id}")
async def get_sync_status(
    sync_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Возвращает состояние запуска синхронизации по его идентификатору."""
    logger.info("Sync status request received: sync_id=%s", sync_id)

    run = await db.get(SyncRun, sync_id)
    if run is None:
        logger.warning("Sync status not found: sync_id=%s", sync_id)
        raise HTTPException(status_code=404, detail="Sync run not found")

    payload = {
        "id": run.id,
        "city": None if run.city == ALL_CITIES_SCOPE else run.city,
        "scope": "all" if run.city == ALL_CITIES_SCOPE else "city",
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
    logger.info(
        "Sync status request completed: sync_id=%s status=%s",
        run.id,
        run.status,
    )
    return payload
