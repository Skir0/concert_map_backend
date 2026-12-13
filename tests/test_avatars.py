from io import BytesIO
from unittest.mock import AsyncMock
from urllib.parse import urlsplit

import httpx
import pytest
import pytest_asyncio
from fastapi import Depends
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.api.avatars import _attempts
from app.core.config import settings
from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.main import app
from app.models.rbac import Role, user_roles
from app.models.user import User
from app.services import avatars

HEADERS = {"X-Requested-With": "avatar"}
URL = "/api/users/me/avatar"


def picture(format="PNG", size=(400, 300)):
    out = BytesIO()
    Image.new("RGB", size, "red").save(out, format=format)
    return out.getvalue()


@pytest_asyncio.fixture
async def avatar_client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "avatar_storage_dir", str(tmp_path))
    _attempts.clear()
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        # The profile in responses includes roles (UserResponse.roles).
        for table in (User.__table__, Role.__table__, user_roles):
            await conn.run_sync(table.create)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions.begin() as db:
        db.add_all([User(id=1, name="first"), User(id=2, name="second")])

    async def override_db():
        async with sessions() as db:
            yield db

    async def override_user(db=Depends(get_db)):
        return await db.scalar(select(User).options(selectinload(User.roles)).where(User.id == 1))

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = override_user
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            yield client, sessions, tmp_path
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        _attempts.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_upload_replace_delete(avatar_client):
    client, sessions, directory = avatar_client
    assert (await client.get("/api/auth/me")).json()["avatar_url"] is None
    response = await client.put(URL, files={"file": ("../../test.png", picture())}, headers=HEADERS)
    assert response.status_code == 200, response.text
    first = response.json()["avatar_url"]
    image_response = await client.get(urlsplit(first).path)
    assert image_response.headers["content-type"] == "image/webp"
    assert "immutable" in image_response.headers["cache-control"]
    with Image.open(BytesIO(image_response.content)) as im:
        assert im.size == (256, 256)
        assert not im.getexif()
    assert (await client.get("/api/auth/me")).json()["avatar_url"] == first
    async with sessions() as db:
        assert (await db.get(User, 2)).avatar_key is None
    second = await client.put(URL, files={"file": ("new.jpg", picture("JPEG"))}, headers=HEADERS)
    assert second.json()["avatar_url"] != first
    assert (await client.get(urlsplit(first).path)).status_code == 404
    assert len(list(directory.glob("*.webp"))) == 1
    for _ in range(2):
        assert (await client.delete(URL, headers=HEADERS)).status_code == 204
    assert (await client.get("/api/auth/me")).json()["avatar_url"] is None
    assert not list(directory.iterdir())


@pytest.mark.asyncio
@pytest.mark.parametrize("data,status", [(b"not an image", 422), (b"x" * (avatars.MAX_FILE_BYTES + 1), 413)])
async def test_invalid_upload_preserves_avatar(avatar_client, data, status):
    client, _, directory = avatar_client
    old = await client.put(URL, files={"file": ("ok.png", picture())}, headers=HEADERS)
    response = await client.put(URL, files={"file": ("fake.png", data, "image/png")}, headers=HEADERS)
    assert response.status_code == status
    assert (await client.get("/api/auth/me")).json()["avatar_url"] == old.json()["avatar_url"]
    assert len(list(directory.iterdir())) == 1


@pytest.mark.asyncio
async def test_csrf_rate_limit_and_chunked_body(avatar_client):
    client, _, _ = avatar_client
    assert (await client.delete(URL)).status_code == 422
    assert (await client.delete(URL, headers={**HEADERS, "Origin": "https://evil.example"})).status_code == 403
    async def oversized():
        for _ in range(6):
            yield b"x" * 1024 * 1024
    assert (await client.put(URL, content=oversized(), headers=HEADERS)).status_code == 413
    for _ in range(9):
        assert (await client.delete(URL, headers=HEADERS)).status_code == 204
    assert (await client.delete(URL, headers=HEADERS)).status_code == 429


@pytest.mark.asyncio
async def test_requires_authentication():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        assert (await client.put(URL, content=b"invalid", headers=HEADERS)).status_code == 401
        assert (await client.delete(URL, headers=HEADERS)).status_code == 401


@pytest.mark.asyncio
async def test_commit_failure_removes_new_file(avatar_client, monkeypatch):
    client, sessions, directory = avatar_client
    old = await client.put(URL, files={"file": ("old.png", picture())}, headers=HEADERS)
    async with sessions() as db:
        monkeypatch.setattr(db, "commit", AsyncMock(side_effect=RuntimeError("DB failure")))
        with pytest.raises(RuntimeError):
            await avatars.replace_avatar(db, 1, picture())
    assert len(list(directory.iterdir())) == 1
    assert (await client.get("/api/auth/me")).json()["avatar_url"] == old.json()["avatar_url"]


def test_pixels_and_animation_rejected(monkeypatch):
    monkeypatch.setattr(avatars, "MAX_PIXELS", 100)
    with pytest.raises(Exception) as exc:
        avatars.encode_avatar(picture())
    assert exc.value.status_code == 422
    monkeypatch.setattr(avatars, "MAX_PIXELS", 20_000_000)
    out = BytesIO()
    Image.new("RGB", (10, 10), "red").save(out, format="PNG", save_all=True, append_images=[Image.new("RGB", (10, 10), "blue")])
    with pytest.raises(Exception) as exc:
        avatars.encode_avatar(out.getvalue())
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_storage_failure_preserves_avatar(avatar_client, monkeypatch):
    client, _, directory = avatar_client
    old = await client.put(URL, files={"file": ("old.png", picture())}, headers=HEADERS)
    def fail_write(data, key):
        (directory / key).write_bytes(b"partial")
        raise OSError("disk full")
    monkeypatch.setattr(avatars, "save_avatar", fail_write)
    response = await client.put(URL, files={"file": ("new.png", picture())}, headers=HEADERS)
    assert response.status_code == 503
    assert len(list(directory.iterdir())) == 1
    assert (await client.get("/api/auth/me")).json()["avatar_url"] == old.json()["avatar_url"]


@pytest.mark.asyncio
async def test_cleanup_keeps_referenced_and_recent_files(avatar_client, monkeypatch):
    import os
    import time
    from app.services import cleanup_avatars
    client, sessions, directory = avatar_client
    response = await client.put(URL, files={"file": ("ok.png", picture())}, headers=HEADERS)
    active = directory / urlsplit(response.json()["avatar_url"]).path.rsplit("/", 1)[-1]
    orphan = directory / "orphan.webp"
    recent = directory / "recent.webp"
    orphan.write_bytes(b"orphan")
    recent.write_bytes(b"recent")
    yesterday = time.time() - 90000
    for path in (active, orphan):
        os.utime(path, (yesterday, yesterday))
    monkeypatch.setattr(cleanup_avatars, "async_session", sessions)
    await cleanup_avatars.cleanup()
    assert active.exists() and recent.exists() and not orphan.exists()


@pytest.mark.asyncio
async def test_concurrent_replacements_postgres(database_client, tmp_path, monkeypatch):
    import asyncio
    from app.services.auth import COOKIE_NAME, create_access_token
    client, sessions = database_client
    monkeypatch.setattr(settings, "avatar_storage_dir", str(tmp_path))
    _attempts.clear()
    async with sessions.begin() as db:
        user = User(name="Avatar", email="avatar@example.com", password_hash="unused", virify=True)
        db.add(user)
        await db.flush()
        user_id = user.id
    client.cookies.set(COOKIE_NAME, create_access_token(user_id, 0))
    responses = await asyncio.gather(*[
        client.put(URL, files={"file": ("image.png", picture())}, headers=HEADERS)
        for _ in range(2)
    ])
    assert [r.status_code for r in responses] == [200, 200]
    async with sessions() as db:
        saved = await db.get(User, user_id)
        assert [p.name for p in tmp_path.iterdir()] == [saved.avatar_key]
    _attempts.clear()
