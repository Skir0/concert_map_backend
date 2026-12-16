from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging

import httpx
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import async_session
from app.models.sync_run import SyncRun
from app.services.event_sync import EventSyncService, delete_expired_events
from app.services.timepad import TimepadService

logger = logging.getLogger(__name__)
ALL_CITIES_SCOPE = "__all__"
SCHEDULED_PAGE_SIZE = 100


async def recover_stale_sync_runs() -> int:
    """Помечает прерванные рестартом запуски как завершившиеся ошибкой."""
    async with async_session() as session:
        stale_runs = (
            await session.execute(
                select(SyncRun.id).where(
                    SyncRun.status.in_(("queued", "running"))
                )
            )
        ).scalars().all()

        if not stale_runs:
            logger.info("Sync recovery: no stale sync runs found")
            return 0

        await session.execute(
            update(SyncRun)
            .where(SyncRun.status.in_(("queued", "running")))
            .values(
                status="failed",
                error="Interrupted by application restart",
                finished_at=datetime.now(timezone.utc),
            )
        )
        await session.commit()

        logger.warning(
            "Sync recovery: %s stale sync runs marked as failed: %s",
            len(stale_runs),
            list(stale_runs),
        )
        return len(stale_runs)


async def run_timepad_sync(
    sync_id: int,
    city: str | None,
    page_size: int,
) -> None:
    """Выполняет один запуск синхронизации до полного завершения."""
    async with async_session() as session:
        run = await session.get(SyncRun, sync_id)
        if run is None:
            logger.error("Sync run %s was not found", sync_id)
            return

        await _mark_running(session, run)

        try:
            await _process_sync(session, run, city, page_size)
            run.status = "succeeded"
            _log_success(run)
        except (httpx.HTTPError, ValueError) as exc:
            await session.rollback()
            run.status = "failed"
            run.error = _format_error(exc)
            logger.warning(
                "Timepad sync %s failed: %s",
                sync_id,
                run.error,
            )
        except Exception:
            await session.rollback()
            run.status = "failed"
            run.error = "Unexpected sync failure; see application logs"
            logger.exception("Timepad sync %s failed unexpectedly", sync_id)
        finally:
            run.finished_at = datetime.now(timezone.utc)
            await session.commit()


async def start_scheduled_timepad_sync() -> int | None:
    """Create and run an all-cities sync unless one is already active."""
    async with async_session() as session:
        active_sync_id = await session.scalar(
            select(SyncRun.id).where(
                SyncRun.status.in_(("queued", "running")),
            )
        )
        if active_sync_id is not None:
            logger.info(
                "Scheduled Timepad sync skipped: sync_id=%s is already active",
                active_sync_id,
            )
            return None

        run = SyncRun(
            city=ALL_CITIES_SCOPE,
            page_size=SCHEDULED_PAGE_SIZE,
            status="queued",
        )
        session.add(run)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            active_sync_id = await session.scalar(
                select(SyncRun.id).where(
                    SyncRun.status.in_(("queued", "running")),
                )
            )
            if active_sync_id is None:
                raise
            logger.info(
                "Scheduled Timepad sync skipped: sync_id=%s became active",
                active_sync_id,
            )
            return None
        await session.refresh(run)
        sync_id = run.id

    await run_timepad_sync(sync_id, None, SCHEDULED_PAGE_SIZE)
    return sync_id


async def timepad_sync_scheduler(interval_seconds: int) -> None:
    """Run a full Timepad sync immediately and repeat on the configured interval."""
    try:
        # Запуск, прерванный перезапуском приложения, блокирует новые.
        await recover_stale_sync_runs()
    except Exception:
        logger.exception("Stale sync runs could not be recovered")
    while True:
        try:
            await start_scheduled_timepad_sync()
        except Exception:
            logger.exception("Scheduled Timepad sync could not be started")
        await asyncio.sleep(interval_seconds)


async def _mark_running(
    session: AsyncSession,
    run: SyncRun,
) -> None:
    """Переводит запуск в состояние выполнения."""
    run.status = "running"
    run.started_at = datetime.now(timezone.utc)
    await session.commit()


async def _process_sync(
    session: AsyncSession,
    run: SyncRun,
    city: str | None,
    page_size: int,
) -> None:
    """Загружает события и сохраняет результат синхронизации."""
    start, end = TimepadService.sync_window(run.started_at)
    logger.info(
        "Timepad sync %s started: scope=%s page_size=%s from=%s to=%s",
        run.id,
        city or "all",
        page_size,
        start.isoformat(),
        end.isoformat(),
    )
    events = await TimepadService().get_all_events(
        city=city,
        page_size=page_size,
        sync_id=run.id,
        start=start,
        end=end,
    )
    result = await EventSyncService(session).sync_events(
        events,
        start,
        end,
        city,
    )
    deleted_events = await delete_expired_events(session)
    run.received = len(events)
    for field in ("synced", "inserted", "updated", "unchanged", "skipped"):
        setattr(run, field, result[field])
    run.current_page = 0
    await session.commit()
    logger.info(
        "Timepad sync %s completed import: received=%s inserted=%s "
        "updated=%s unchanged=%s skipped=%s deleted=%s",
        run.id,
        run.received,
        run.inserted,
        run.updated,
        run.unchanged,
        run.skipped,
        deleted_events,
    )


def _log_success(run: SyncRun) -> None:
    """Логирует итог успешной синхронизации."""
    logger.info(
        "Timepad sync %s succeeded: received=%s inserted=%s updated=%s "
        "unchanged=%s skipped=%s",
        run.id,
        run.received,
        run.inserted,
        run.updated,
        run.unchanged,
        run.skipped,
    )


def _format_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        body = exc.response.text[:500].strip()
        if body.lstrip().startswith("<"):
            body = ""
        return (
            f"{type(exc).__name__}: HTTP {status_code}"
            + (f" - {body}" if body else "")
        )

    if isinstance(exc, httpx.TimeoutException):
        return (
            f"{type(exc).__name__}: Timepad did not respond within "
            f"{30} seconds"
        )

    detail = str(exc).strip()
    return f"{type(exc).__name__}: {detail or repr(exc)}"
