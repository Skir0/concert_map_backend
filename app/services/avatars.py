"""Bounded image processing and local avatar storage."""
import logging
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import anyio
from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models.user import User

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000
logger = logging.getLogger(__name__)
processing_limit = anyio.CapacityLimiter(2)


def encode_avatar(data: bytes) -> bytes:
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "Avatar must be at most 5 MiB")
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as source:
            if source.width * source.height > MAX_PIXELS:
                raise HTTPException(422, "Avatar must be at most 20 megapixels")
            if getattr(source, "n_frames", 1) != 1:
                raise HTTPException(422, "Animated avatars are not supported")
            source.load()
            oriented = ImageOps.exif_transpose(source)
            resized = ImageOps.fit(oriented.convert("RGBA"), (256, 256), method=Image.Resampling.LANCZOS)
            # A fresh image prevents EXIF/XMP/ICC metadata from being inherited.
            clean = Image.new("RGBA", resized.size)
            clean.paste(resized)
            output = BytesIO()
            clean.save(output, format="WEBP", quality=80, method=4)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Invalid image; use JPEG, PNG or WebP") from exc


def save_avatar(data: bytes, key: str) -> None:
    directory = Path(settings.avatar_storage_dir)
    directory.mkdir(parents=True, exist_ok=True)
    # The UUID is not exposed until this write and the DB commit finish.
    with (directory / key).open("xb") as output:
        output.write(data)


def remove_avatar(key: str | None) -> None:
    if key is None:
        return
    try:
        (Path(settings.avatar_storage_dir) / key).unlink(missing_ok=True)
    except OSError:
        logger.exception("Avatar cleanup failed for %s; retry with cleanup_avatars", key)


async def replace_avatar(db: AsyncSession, user_id: int, data: bytes | None) -> User:
    key = None
    if data is not None:
        encoded = await anyio.to_thread.run_sync(encode_avatar, data, limiter=processing_limit)
        key = f"{uuid4().hex}.webp"
        try:
            await anyio.to_thread.run_sync(save_avatar, encoded, key)
        except OSError as exc:
            await anyio.to_thread.run_sync(remove_avatar, key)
            raise HTTPException(503, "Avatar storage unavailable") from exc
    try:
        # Refresh the identity map: authentication may have loaded an old key.
        # Roles are loaded too: the response (UserResponse) includes them, and a lazy
        # load after the request would fail with 500 (OWASP A10).
        user = await db.scalar(
            select(User).options(selectinload(User.roles)).where(User.id == user_id)
            .with_for_update().execution_options(populate_existing=True)
        )
        if user is None:
            raise HTTPException(404, "User not found")
        old_key = user.avatar_key
        user.avatar_key = key
        await db.commit()
    except Exception:
        await db.rollback()
        await anyio.to_thread.run_sync(remove_avatar, key)
        raise
    await anyio.to_thread.run_sync(remove_avatar, old_key)
    return user
