import asyncio
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sync_run import SyncRun
from app.services import sync_worker

pytestmark = pytest.mark.asyncio


@pytest.fixture
def session(monkeypatch):
    db = AsyncMock(spec=AsyncSession)
    db.__aenter__.return_value = db
    monkeypatch.setattr(sync_worker, "async_session", Mock(return_value=db))
    return db


@pytest.mark.parametrize("error", [None, ValueError("bad payload"),
                                 httpx.ReadTimeout("timeout"), RuntimeError("unexpected")])
async def test_sync_finishes_with_status_and_rolls_back_errors(session, monkeypatch, error):
    run = SyncRun(id=1, status="queued")
    session.get.return_value = run
    process = AsyncMock(side_effect=error)
    monkeypatch.setattr(sync_worker, "_process_sync", process)

    await sync_worker.run_timepad_sync(1, "msk", 10)

    assert run.status == ("failed" if error else "succeeded")
    assert run.started_at <= run.finished_at
    assert bool(run.error) == bool(error)
    assert session.rollback.await_count == int(error is not None)
    assert session.commit.await_count == 2
    process.assert_awaited_once_with(session, run, "msk", 10)


async def test_missing_sync_does_not_commit(session):
    session.get.return_value = None
    await sync_worker.run_timepad_sync(999, None, 10)
    session.commit.assert_not_awaited()


async def test_scheduled_sync_skips_when_all_cities_sync_is_active(session):
    session.scalar.return_value = 41

    result = await sync_worker.start_scheduled_timepad_sync()

    assert result is None
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


async def test_scheduled_sync_creates_full_catalog_run(session, monkeypatch):
    session.scalar.return_value = None

    async def set_run_id(run):
        run.id = 42

    session.refresh.side_effect = set_run_id
    run_sync = AsyncMock()
    monkeypatch.setattr(sync_worker, "run_timepad_sync", run_sync)

    sync_id = await sync_worker.start_scheduled_timepad_sync()

    assert sync_id == 42
    created_run = session.add.call_args.args[0]
    assert created_run.city == sync_worker.ALL_CITIES_SCOPE
    assert created_run.page_size == sync_worker.SCHEDULED_PAGE_SIZE
    assert created_run.status == "queued"
    session.commit.assert_awaited_once()
    run_sync.assert_awaited_once_with(42, None, sync_worker.SCHEDULED_PAGE_SIZE)


@pytest.mark.parametrize("stale_ids", [[], [1, 2]])
async def test_recover_stale_runs(session, stale_ids):
    result = Mock()
    result.scalars.return_value.all.return_value = stale_ids
    session.execute.return_value = result
    assert await sync_worker.recover_stale_sync_runs() == len(stale_ids)
    assert session.commit.await_count == int(bool(stale_ids))


async def test_scheduler_recovers_stale_runs_before_first_sync(monkeypatch):
    calls = []
    monkeypatch.setattr(sync_worker, "recover_stale_sync_runs",
                        AsyncMock(side_effect=lambda: calls.append("recover")))
    monkeypatch.setattr(sync_worker, "start_scheduled_timepad_sync",
                        AsyncMock(side_effect=lambda: calls.append("sync")))
    monkeypatch.setattr(sync_worker.asyncio, "sleep", AsyncMock(side_effect=asyncio.CancelledError))

    with pytest.raises(asyncio.CancelledError):
        await sync_worker.timepad_sync_scheduler(60)

    assert calls == ["recover", "sync"]
