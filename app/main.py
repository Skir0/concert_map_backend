import logging
from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI, Request

from app.core.logging import TRACE, configure_logging

configure_logging()
logger = logging.getLogger(__name__)

from app.api.db_events import router as db_events_router
from app.api.kudago_events import router as kudago_events_router
from app.api.sync import router as sync_router
from app.api.auth import router as auth_router
from app.api.groups import router as groups_router
from app.api.users import router as users_router
from app.api.events import router as events_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Application started")
    yield
    logger.info("Application stopped")


app = FastAPI(
    title="ConcertMap API",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = monotonic()
    # Do not log query strings, bodies, cookies or authorization headers.
    logger.log(TRACE, "Request started: %s %s", request.method, request.url.path)
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.error(
            "Request failed: %s %s (%s)",
            request.method, request.url.path, type(exc).__name__,
        )
        raise
    level = logging.INFO
    if response.status_code >= 500:
        level = logging.ERROR
    elif response.status_code >= 400:
        level = logging.WARNING
    logger.log(
        level, "%s %s status=%s duration=%.3fs",
        request.method, request.url.path, response.status_code, monotonic() - started,
    )
    return response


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
