from __future__ import annotations

from datetime import datetime, timezone
import logging

import httpx

from app.db.database import async_session
from app.models.sync_run import SyncRun
from app.services.event_sync import EventSyncService
from app.services.kudago import KudaGoService

logger = logging.getLogger(__name__)


async def run_kudago_sync(sync_id: int, city: str, page_size: int) -> None:
    async with async_session() as session:
        run = await session.get(SyncRun, sync_id)
        if run is None:
            logger.error("Sync run %s was not found", sync_id)
            return

        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        await session.commit()

        try:
            events = await KudaGoService().get_all_events(
                city=city,
                page_size=page_size,
            )
            result = await EventSyncService(session).sync_events(events)
            run.received = len(events)
            run.synced = result["synced"]
            run.skipped = result["skipped"]
            run.status = "succeeded"
        except (httpx.HTTPError, ValueError) as exc:
            await session.rollback()
            run.status = "failed"
            run.error = _format_error(exc)
            logger.warning(
                "KudaGo sync %s failed: %s",
                sync_id,
                run.error,
            )
        except Exception:
            await session.rollback()
            run.status = "failed"
            run.error = "Unexpected sync failure; see application logs"
            logger.exception("KudaGo sync %s failed unexpectedly", sync_id)
        finally:
            run.finished_at = datetime.now(timezone.utc)
            await session.commit()


def _format_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        body = exc.response.text[:500].strip()
        return (
            f"{type(exc).__name__}: HTTP {status_code}"
            + (f" - {body}" if body else "")
        )

    if isinstance(exc, httpx.TimeoutException):
        return (
            f"{type(exc).__name__}: KudaGo did not respond within "
            f"{15} seconds"
        )

    detail = str(exc).strip()
    return f"{type(exc).__name__}: {detail or repr(exc)}"
