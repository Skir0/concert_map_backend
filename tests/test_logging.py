import logging
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from app.core.logging import TRACE, rotating_file_handler
from app.main import app, log_requests


def test_rolling_file_preserves_records_and_limits_archives(tmp_path):
    handler = rotating_file_handler(tmp_path / "log.txt", maxBytes=80, backupCount=2)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    try:
        for index in range(20):
            handler.handle(logging.LogRecord("app.test", logging.INFO, __file__, 0,
                                             "Запись %s", (index,), None))
    finally:
        handler.close()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["log.1.txt", "log.2.txt", "log.txt"]
    assert "Запись 19" in (tmp_path / "log.txt").read_text(encoding="utf-8")
    assert "Запись" in (tmp_path / "log.1.txt").read_text(encoding="utf-8")
    assert "Запись" in (tmp_path / "log.2.txt").read_text(encoding="utf-8")


@pytest.mark.asyncio
@pytest.mark.parametrize("path,level", [("/health", logging.INFO), ("/missing", logging.WARNING)])
async def test_http_logging_omits_secrets(path, level, caplog):
    with caplog.at_level(TRACE, logger="app.main"):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            await client.get(path, params={"token": "query-secret"},
                             headers={"Authorization": "Bearer header-secret", "Cookie": "cookie-secret"})
    records = [record for record in caplog.records if record.name == "app.main"]
    assert [record.levelno for record in records] == [TRACE, level]
    assert all(secret not in caplog.text for secret in ("query-secret", "header-secret", "cookie-secret"))


@pytest.mark.asyncio
async def test_unhandled_request_error_is_logged_and_reraised(caplog):
    request = Mock(method="GET")
    request.url.path = "/api/events"
    with pytest.raises(RuntimeError):
        await log_requests(request, AsyncMock(side_effect=RuntimeError("sensitive detail")))
    assert "Request failed: GET /api/events (RuntimeError)" in caplog.text
    assert "sensitive detail" not in caplog.text
