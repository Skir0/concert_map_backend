import logging
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from app.db.database import async_session
from app.core.config import settings
from app.models import User
from app.models.rbac import Role, user_roles

from fastapi import FastAPI

from app.api.db_events import router as db_events_router
from app.api.kudago_events import router as kudago_events_router
from app.api.sync import router as sync_router
from app.api.auth import router as auth_router
from app.api.groups import router as groups_router
from app.api.users import router as users_router
from app.api.admin import router as admin_router
from app.api.events import router as events_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logging.getLogger("app").setLevel(logging.INFO)

app = FastAPI(
    title="ConcertMap API",
    version="1.0.0",
)


@app.on_event("startup")
async def bootstrap_admin_role() -> None:
    """Promote an already registered account configured by ADMIN_EMAIL."""
    email = (settings.admin_email or "").strip().lower()
    if not email:
        return
    async with async_session() as db:
        user = await db.scalar(select(User).where(func.lower(User.email) == email))
        if user is None:
            logging.getLogger("app.auth").warning(
                "ADMIN_EMAIL does not match an existing user; no admin role assigned"
            )
            return
        role = await db.scalar(select(Role).where(Role.name == "admin"))
        if role is None:
            logging.getLogger("app.auth").error("RBAC roles are missing; run database migrations")
            return
        existing = await db.scalar(
            select(user_roles.c.user_id).where(
                user_roles.c.user_id == user.id,
                user_roles.c.role_id == role.id,
            )
        )
        if existing is None:
            await db.execute(
                insert(user_roles)
                .values(user_id=user.id, role_id=role.id)
                .on_conflict_do_nothing()
            )
            await db.commit()
            logging.getLogger("app.auth").info("Configured administrator role for user id=%s", user.id)


app.include_router(kudago_events_router)
app.include_router(db_events_router)
app.include_router(sync_router)
app.include_router(auth_router)
app.include_router(groups_router)
app.include_router(users_router)
app.include_router(admin_router)
app.include_router(events_router)


@app.get("/")
async def root():
    return {
        "service": "ConcertMap API",
        "status": "running",
    }


@app.get("/health")
async def health():
    return {
        "status": "ok",
    }
