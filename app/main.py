import asyncio
import logging
from contextlib import suppress
from contextlib import asynccontextmanager
from time import monotonic
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from app.db.database import async_session
from app.core.config import settings
from app.services.sync_worker import timepad_sync_scheduler
from app.models import User
from app.models.rbac import Role, user_roles

from fastapi import FastAPI, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware

from app.core.logging import TRACE, configure_logging

configure_logging()
logger = logging.getLogger(__name__)

from app.api.db_events import router as db_events_router
from app.api.timepad_events import router as timepad_events_router
from app.api.sync import router as sync_router
from app.api.language_preferences import router as language_preferences_router
from app.api.auth import router as auth_router
from app.api.avatars import router as avatars_router
from app.api.account_changes import router as account_changes_router
from app.api.groups import router as groups_router
from app.api.users import router as users_router
from app.api.news import router as news_router
from app.api.search import router as search_router
from app.api.admin import router as admin_router
from app.api.events import router as events_router
from app.api.event_admin import router as event_admin_router
from app.api.telegram_moderation import router as telegram_moderation_router
from app.api.geocoding import router as geocoding_router
from app.api.support import router as support_router, admin_router as support_admin_router
from app.api.support_ws import support_websocket
from app.api.notifications_ws import notifications_websocket
from app.api.support_page import router as support_page_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await bootstrap_admin_role()
    sync_task = asyncio.create_task(
        timepad_sync_scheduler(settings.timepad_sync_interval_seconds)
    )
    logger.info("Application started")
    try:
        yield
    finally:
        sync_task.cancel()
        with suppress(asyncio.CancelledError):
            await sync_task
        logger.info("Application stopped")


app = FastAPI(
    title="ConcertMap API",
    description=(
        "REST API сервиса ConcertMap: события, группы, заявки, пользователи, "
        "модерация и синхронизация с Timepad. Аутентификация — HttpOnly-cookie "
        "`users_access_token` (JWT, HS256), которую устанавливает "
        "`POST /api/auth/login`. Ошибки — `{\"detail\": \"...\"}` (FastAPI), "
        "HTTP 422 — ошибки валидации. Спецификация сгенерирована из приложения "
        "(`GET /openapi.json`); при изменении маршрутов файл перегенерируется."
    ),
    version="1.0.0",
    lifespan=lifespan,
    openapi_url="/openapi.json" if settings.enable_api_docs else None,
    docs_url="/docs" if settings.enable_api_docs else None,
    redoc_url="/redoc" if settings.enable_api_docs else None,
    openapi_tags=[
        {
            "name": "Auth",
            "description": "Регистрация, вход и завершение cookie-сессии.",
        },
        {
            "name": "Frontend Events",
            "description": "События и города для клиентского приложения.",
        },
        {
            "name": "DB Events",
            "description": "События, сохранённые в локальной базе данных.",
        },
        {
            "name": "Timepad Events",
            "description": "Прокси-доступ к событиям внешнего API Timepad.",
        },
        {
            "name": "DB Groups",
            "description": "Создание групп и присоединение к ним.",
        },
        {
            "name": "Users",
            "description": "Профили пользователей и личный кабинет.",
        },
        {
            "name": "Admin",
            "description": "Операции администратора, защищённые RBAC.",
        },
        {
            "name": "Sync",
            "description": "Синхронизация событий из Timepad.",
        },
        {
            "name": "system",
            "description": "Проверка доступности сервера.",
        },
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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


app.include_router(timepad_events_router)
app.include_router(db_events_router)
app.include_router(sync_router)
app.include_router(language_preferences_router)
app.include_router(auth_router)
app.include_router(avatars_router)
app.include_router(account_changes_router)
app.include_router(groups_router)
app.include_router(users_router)
app.include_router(news_router)
app.include_router(search_router)
app.include_router(admin_router)
app.include_router(events_router)
app.include_router(event_admin_router)
app.include_router(telegram_moderation_router)
app.include_router(geocoding_router)
app.include_router(support_router)
app.include_router(support_admin_router)
if settings.enable_api_docs:
    # Manual test page of the support chat: development only.
    app.include_router(support_page_router)


@app.websocket("/ws/support")
async def support_ws(websocket: WebSocket):
    await support_websocket(websocket)


@app.websocket("/ws/notifications")
async def notifications_ws(websocket: WebSocket):
    await notifications_websocket(websocket)


@app.get("/")
async def root():
    return {
        "service": "ConcertMap API",
        "status": "running",
    }


@app.get("/health", tags=["system"])
async def health():
    return {
        "status": "ok",
    }


@app.get("/api/health", tags=["system"])
async def api_health():
    """Проверка доступности сервера. Контракт — api/openapi.yaml."""
    return {
        "status": "ok",
    }
