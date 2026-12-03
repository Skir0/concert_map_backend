"""Run with python -m app.services.cleanup_avatars (e.g. daily).

Remove unreferenced files older than 24 hours, including failed deletions and
files left by interrupted uploads or account deletion. Back up files with DB.
"""
import asyncio
import time
from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.db.database import async_session, engine
from app.models.user import User
from app.services.avatars import remove_avatar


async def cleanup():
    cutoff = time.time() - 86400
    # Enumerate before reading references, so newly published uploads cannot
    # enter the deletion set after the DB snapshot.
    candidates = [p for p in Path(settings.avatar_storage_dir).glob("*.webp") if p.stat().st_mtime < cutoff]
    async with async_session() as db:
        referenced = set((await db.scalars(select(User.avatar_key).where(User.avatar_key.is_not(None)))).all())
    for path in candidates:
        if path.name not in referenced:
            remove_avatar(path.name)


async def main():
    try:
        await cleanup()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
