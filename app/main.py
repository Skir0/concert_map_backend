import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from app.api.db_events import router as db_events_router
from app.api.events import router as events_router
from app.api.kudago_events import router as kudago_events_router
from app.api.sync import router as sync_router
from app.services.sync_worker import recover_stale_sync_runs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logging.getLogger("app").setLevel(logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI):
    logger.info("Application startup: checking for stale sync runs")
    await recover_stale_sync_runs()
    logger.info("Application startup completed")
    yield
    logger.info("Application shutdown")


app = FastAPI(
    title="ConcertMap API",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def log_http_requests(request: Request, call_next):
    started = time.monotonic()
    logger.info(
        "HTTP request: method=%s path=%s",
        request.method,
        request.url.path,
    )
    response = await call_next(request)
    duration = time.monotonic() - started
    logger.info(
        "HTTP response: method=%s path=%s status=%s duration=%.3fs",
        request.method,
        request.url.path,
        response.status_code,
        duration,
    )
    return response


app.include_router(kudago_events_router)
app.include_router(db_events_router)
app.include_router(events_router)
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
