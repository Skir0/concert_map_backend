import hashlib
import hmac
import json
import logging
from time import monotonic

from fastapi import HTTPException
from fastapi_mail.errors import ConnectionErrors
from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.models.user import User
from app.services.auth import password_hasher
from app.services.email_verification import send_email


logger = logging.getLogger(__name__)
TOKEN_MAX_AGE = 30 * 60
serializer = URLSafeTimedSerializer(settings.jwt_secret_key.get_secret_value())


class RequestLimiter:
    """Small per-process limiter; shared storage is needed for multiple workers."""

    def __init__(self):
        self.attempts: dict[int, list[float]] = {}
        self.sent: dict[int, float] = {}

    def check(self, user_id: int) -> None:
        now = monotonic()
        self.attempts = {key: [t for t in times if now - t < 900]
                         for key, times in self.attempts.items() if now - times[-1] < 900}
        self.sent = {key: t for key, t in self.sent.items() if now - t < 60}
        attempts = self.attempts.setdefault(user_id, [])
        if len(attempts) >= 5 or user_id in self.sent:
            raise HTTPException(429, "Слишком много запросов. Попробуйте позже.")
        attempts.append(now)

    def reserve_email(self, user_id: int) -> None:
        # No await between checking and reserving: concurrent requests cannot send twice.
        now = monotonic()
        if now - self.sent.get(user_id, float('-inf')) < 60:
            raise HTTPException(429, "Повторное письмо можно отправить через минуту.")
        self.sent[user_id] = now


limiter = RequestLimiter()


def account_stamp(user: User) -> str:
    state = json.dumps([user.id, user.email, user.password_hash, user.auth_version])
    return hmac.new(settings.jwt_secret_key.get_secret_value().encode(),
                    state.encode(), hashlib.sha256).hexdigest()


def create_change_token(user: User, kind: str, new_email: str | None = None) -> str:
    return serializer.dumps({"user_id": user.id, "stamp": account_stamp(user),
                             "new_email": new_email}, salt=f"change-{kind}-v1")


async def confirmation_user(db: AsyncSession, token: str, kind: str) -> tuple[User, dict]:
    error = HTTPException(400, "Ссылка недействительна, истекла или уже использована.")
    try:
        data = serializer.loads(token, salt=f"change-{kind}-v1", max_age=TOKEN_MAX_AGE)
        if not isinstance(data, dict) or type(data.get("user_id")) is not int:
            raise error
        if not 0 < data["user_id"] <= 2147483647 or not isinstance(data.get("stamp"), str):
            raise error
    except BadData as exc:
        raise error from exc
    # Serialize confirmations and re-read the state after waiting for another transaction.
    user = await db.scalar(select(User).where(User.id == data["user_id"])
                           .with_for_update().execution_options(populate_existing=True))
    if (user is None or not user.virify or not user.password_hash
            or not hmac.compare_digest(account_stamp(user), data["stamp"])):
        raise error
    return user, data


async def check_current_password(user: User, password: str) -> None:
    limiter.check(user.id)
    if not await run_in_threadpool(password_hasher.verify, password, user.password_hash):
        raise HTTPException(400, "Неверный текущий пароль.")


async def send_change_email(user: User, kind: str, recipient: str) -> None:
    limiter.reserve_email(user.id)
    token = create_change_token(user, kind, recipient if kind == "email" else None)
    # The fragment never reaches HTTP access logs or Referer headers.
    url = f"{settings.base_url.rstrip('/')}/account/change-{kind}#token={token}"
    subject = "Подтверждение смены почты" if kind == "email" else "Подтверждение смены пароля"
    try:
        await send_email(recipient, subject,
                         f"{subject}: {url}\nСсылка действует 30 минут.\n"
                         "Если вы не запрашивали изменение, проигнорируйте это письмо.")
    except ConnectionErrors as exc:
        raise HTTPException(503, "Не удалось отправить письмо. Повторите запрос позже.") from exc


async def notify_account_change(recipient: str, kind: str) -> None:
    try:
        await send_email(recipient, "Данные аккаунта изменены",
                         "Email вашего аккаунта изменён." if kind == "email"
                         else "Пароль вашего аккаунта изменён. Все сессии завершены.")
    except Exception:
        # The change is already committed. Never report it as a failed confirmation.
        logger.warning("Could not send account change notification")
