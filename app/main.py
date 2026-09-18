from fastapi import FastAPI

from app.api.artists import router as artists_router
from app.api.db_events import router as db_events_router
from app.api.kudago_events import router as kudago_events_router
from app.api.sync import router as sync_router

app = FastAPI(
    title="ConcertMap API",
    version="1.0.0",
)


app.include_router(kudago_events_router)
#app.include_router(artists_router)
app.include_router(db_events_router)
app.include_router(sync_router)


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
