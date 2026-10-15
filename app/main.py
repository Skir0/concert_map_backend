import logging

from fastapi import FastAPI

from app.api.db_events import router as db_events_router
from app.api.kudago_events import router as kudago_events_router
from app.api.sync import router as sync_router
from app.api.auth import router as auth_router
from app.api.groups import router as groups_router
from app.api.users import router as users_router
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


app.include_router(kudago_events_router)
app.include_router(db_events_router)
app.include_router(sync_router)
app.include_router(auth_router)
app.include_router(groups_router)
app.include_router(users_router)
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
