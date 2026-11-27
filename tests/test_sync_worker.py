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


@pytest.mark.parametrize("stale_ids", [[], [1, 2]])
async def test_recover_stale_runs(session, stale_ids):
    result = Mock()
    result.scalars.return_value.all.return_value = stale_ids
    session.execute.return_value = result
    assert await sync_worker.recover_stale_sync_runs() == len(stale_ids)
    assert session.commit.await_count == int(bool(stale_ids))
